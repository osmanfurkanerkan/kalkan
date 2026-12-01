"""classifier-svc giriş noktası."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import signal
import threading

from classifier_svc.config import Settings
from classifier_svc.grpc_server import build_grpc_server
from classifier_svc.metrics import ClassifierMetrics, start_observability_server
from classifier_svc.onnx_classifier import OnnxModulationClassifier
from classifier_svc.storage_minio import MinioModelLoader


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "classifier-svc",
            "msg": record.getMessage(),
        }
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
    logger = logging.getLogger("classifier_svc")

    ready = False
    metrics = ClassifierMetrics()
    http_server = start_observability_server(settings.http_port, metrics, lambda: ready)

    loader = MinioModelLoader(
        endpoint_url=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
    )
    model_path = loader.ensure_model_downloaded(
        bucket=settings.model_bucket,
        key=settings.model_key,
        local_path=settings.model_local_path,
    )
    engine = OnnxModulationClassifier(model_path=model_path, model_version=settings.model_version)
    grpc_server, bound_port = build_grpc_server(engine=engine, metrics=metrics, port=settings.grpc_port)

    stop_event = threading.Event()

    def handle_signal(_signum, _frame) -> None:
        logger.info("Kapatma sinyali alindi, classifier-svc durduruluyor")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    grpc_server.start()
    ready = True
    logger.info(f"classifier-svc baslatildi (grpc=:{bound_port}, http=:{settings.http_port}, model={settings.model_version})")

    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=0.5)
    finally:
        ready = False
        grpc_server.stop(grace=3.0)
        http_server.shutdown()
        logger.info("classifier-svc temiz sekilde kapatildi")


if __name__ == "__main__":
    main()
