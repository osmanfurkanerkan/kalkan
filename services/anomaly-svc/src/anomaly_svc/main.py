"""anomaly-svc giriş noktası (Redis bağlantısı + Kafka manuel offset commit döngüsü)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import signal
import threading

from confluent_kafka import Consumer, KafkaError

from anomaly_svc.config import Settings
from anomaly_svc.kafka_io import KafkaJammingPublisher
from anomaly_svc.metrics import AnomalyMetrics, start_observability_server
from anomaly_svc.service import AnomalyService
from anomaly_svc.state_store import RedisAnomalyStore


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "anomaly-svc",
            "msg": record.getMessage(),
        }
        for key in ("correlation_id", "sensor_id", "anomaly_id"):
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
    logger = logging.getLogger("anomaly_svc")

    ready = False
    metrics = AnomalyMetrics()
    http_server = start_observability_server(settings.http_port, metrics, lambda: ready)

    store = RedisAnomalyStore(settings.redis_url)
    store.ping()
    publisher = KafkaJammingPublisher(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        topic_detected=settings.kafka_topic_jamming_detected,
        topic_cleared=settings.kafka_topic_jamming_cleared,
    )
    service = AnomalyService(
        store=store,
        publisher=publisher,
        rules=settings.rules,
        metrics=metrics,
    )

    consumer = Consumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": settings.kafka_group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([settings.kafka_topic_detections])

    stop_event = threading.Event()

    def handle_signal(_signum, _frame) -> None:
        logger.info("Kapatma sinyali alindi, anomaly-svc durduruluyor")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    ready = True
    logger.info(
        f"anomaly-svc baslatildi ({settings.kafka_topic_detections} -> "
        f"{settings.kafka_topic_jamming_detected} / {settings.kafka_topic_jamming_cleared})"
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
                service.process_detections_envelope(msg.value())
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
        store.close()
        http_server.shutdown()
        logger.info("anomaly-svc temiz sekilde kapatildi")


if __name__ == "__main__":
    main()
