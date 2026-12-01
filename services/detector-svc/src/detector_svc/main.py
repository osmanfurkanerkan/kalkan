"""detector-svc giriş noktası (MinIO model yükleme + Kafka manuel offset commit döngüsü)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import signal
import threading

from confluent_kafka import Consumer, KafkaError

from detector_svc.classifier_client import CircuitBreaker, GrpcClassifierClient
from detector_svc.config import Settings
from detector_svc.kafka_io import KafkaDetectionPublisher
from detector_svc.metrics import DetectorMetrics, start_observability_server
from detector_svc.onnx_detector import OnnxYoloDetector
from detector_svc.service import DetectorService
from detector_svc.storage_minio import MinioObjectStore


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "detector-svc",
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
    logger = logging.getLogger("detector_svc")

    ready = False
    metrics = DetectorMetrics()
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

    logger.info(
        f"ONNX model hazirlaniyor: s3://{settings.model_bucket}/{settings.model_key} -> {settings.model_local_path}"
    )
    model_path = store.ensure_model_downloaded(
        bucket=settings.model_bucket,
        key=settings.model_key,
        local_path=settings.model_local_path,
    )
    engine = OnnxYoloDetector(
        model_path=model_path,
        imgsz=settings.imgsz,
        conf_thresh=settings.conf_thresh,
        iou_thresh=settings.iou_thresh,
    )
    publisher = KafkaDetectionPublisher(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        topic=settings.kafka_topic_detections,
    )
    classifier_client = None
    if settings.classifier_grpc_target:
        classifier_client = GrpcClassifierClient(
            target=settings.classifier_grpc_target,
            timeout_sec=settings.classifier_timeout_sec,
            breaker=CircuitBreaker(
                failure_threshold=settings.classifier_cb_failures,
                recovery_timeout_sec=settings.classifier_cb_recovery_sec,
            ),
        )
        logger.info(
            f"classifier-svc istemcisi aktif (target={settings.classifier_grpc_target}, "
            f"timeout={settings.classifier_timeout_sec}s)"
        )

    service = DetectorService(
        store=store,
        engine=engine,
        publisher=publisher,
        model_version=settings.model_version,
        metrics=metrics,
        classifier=classifier_client,
        iq_bucket=settings.iq_bucket,
    )

    consumer = Consumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": settings.kafka_group_id,
            "auto.offset.reset": "earliest",
            # [DİKKAT] Otomatik commit KAPALI: ONNX çıkarım + Kafka yayını bitmeden offset ilerlemez.
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([settings.kafka_topic_frames])

    stop_event = threading.Event()

    def handle_signal(_signum, _frame) -> None:
        logger.info("Kapatma sinyali alindi, detector-svc durduruluyor")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ready = True
    logger.info(
        f"detector-svc baslatildi (model={settings.model_version}, "
        f"{settings.kafka_topic_frames} -> {settings.kafka_topic_detections})"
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
                service.process_frame_envelope(msg.value())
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
        if classifier_client is not None:
            classifier_client.close()
        http_server.shutdown()
        logger.info("detector-svc temiz sekilde kapatildi")


if __name__ == "__main__":
    main()
