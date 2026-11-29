"""sensor-ingest servisi giriş noktası."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import signal
import threading

from sensor_ingest.config import Settings
from sensor_ingest.grpc_server import create_grpc_server
from sensor_ingest.kafka_publisher import KafkaEventPublisher
from sensor_ingest.metrics import IngestMetrics, start_observability_server
from sensor_ingest.service import IngestService
from sensor_ingest.storage_minio import MinioObjectStore


class JsonFormatter(logging.Formatter):
    """Bölüm 16: Loki/gözlemlenebilirlik için yapılandırılmış tek satır JSON log."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "sensor-ingest",
            "msg": record.getMessage(),
        }
        for key in ("correlation_id", "sensor_id", "blocks_stored", "total_samples"):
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
    logger = logging.getLogger("sensor_ingest")

    ready = False
    metrics = IngestMetrics()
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
    publisher = KafkaEventPublisher(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        topic=settings.kafka_topic_iq_blocks,
    )
    service = IngestService(
        store=store,
        publisher=publisher,
        bucket=settings.minio_bucket,
        block_samples=settings.block_samples,
        metrics=metrics,
    )
    grpc_server = create_grpc_server(ingest_service=service, port=settings.grpc_port)

    stop_event = threading.Event()

    def handle_signal(_signum, _frame) -> None:
        logger.info("Kapatma sinyali alindi, graceful shutdown baslatiliyor")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    grpc_server.start()
    ready = True
    logger.info(
        f"sensor-ingest baslatildi (gRPC=:{settings.grpc_port}, HTTP=:{settings.http_port}, "
        f"block_samples={settings.block_samples})"
    )

    stop_event.wait()
    ready = False
    grpc_server.stop(grace=5)
    publisher.close()
    http_server.shutdown()
    logger.info("sensor-ingest temiz sekilde kapatildi")


if __name__ == "__main__":
    main()
