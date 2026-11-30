"""dsp-svc servisi giriş noktası (Kafka manuel offset commit döngüsü)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import signal
import threading

from confluent_kafka import Consumer, KafkaError

from dsp_svc.config import Settings
from dsp_svc.kafka_io import KafkaFramePublisher
from dsp_svc.metrics import DspMetrics, start_observability_server
from dsp_svc.service import DspService
from dsp_svc.storage_minio import MinioObjectStore


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "dsp-svc",
            "msg": record.getMessage(),
        }
        for key in ("correlation_id", "sensor_id", "frame_id", "object_key"):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))


def main() -> None:
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    logger = logging.getLogger("dsp_svc")

    ready = False
    metrics = DspMetrics()
    http_server = start_observability_server(
        port=settings.http_port,
        metrics=metrics,
        is_ready_fn=lambda: ready,
    )

    store = MinioObjectStore(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
    )
    publisher = KafkaFramePublisher(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        topic=settings.kafka_topic_frames,
    )
    service = DspService(
        store=store,
        publisher=publisher,
        spectrogram_bucket=settings.minio_bucket_spectrograms,
        stft_config=settings.stft,
        metrics=metrics,
    )

    consumer = Consumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": settings.kafka_group_id,
            "auto.offset.reset": "earliest",
            # [DİKKAT] Otomatik commit KAPALI: MinIO PNG + Kafka yayını bitmeden offset ilerlemez.
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([settings.kafka_topic_iq_blocks])

    stop_event = threading.Event()

    def handle_signal(_signum, _frame) -> None:
        logger.info("Kapatma sinyali alindi, dsp-svc durduruluyor")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ready = True
    logger.info(
        f"dsp-svc baslatildi (topic={settings.kafka_topic_iq_blocks} -> {settings.kafka_topic_frames}, "
        f"fft_size={settings.stft.fft_size}, hop_size={settings.stft.hop_size})"
    )

    try:
        while not stop_event.is_set():
            msg = consumer.poll(timeout=0.5)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error(f"Kafka tuketici hatasi: {msg.error()}")
                continue

            try:
                service.process_iq_block_envelope(msg.value())
                consumer.commit(message=msg, asynchronous=False)
            except ValueError:
                logger.exception("Bozuk veya beklenmeyen mesaj atlandi (poison pill)")
                consumer.commit(message=msg, asynchronous=False)
            except Exception:
                logger.exception("Gecici isleme hatasi; offset commit edilmedi")
    finally:
        ready = False
        consumer.close()
        publisher.close()
        http_server.shutdown()
        logger.info("dsp-svc temiz sekilde kapatildi")


if __name__ == "__main__":
    main()
