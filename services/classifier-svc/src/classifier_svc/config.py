"""classifier-svc ortam değişkeni yapılandırması (12-Factor App)."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    grpc_port: int = 50052
    http_port: int = 8004
    log_level: str = "INFO"

    model_version: str = "modcls-v1"
    model_bucket: str = "kalkan-models"
    model_key: str = "classifier/modcls-v1/model.onnx"
    model_local_path: str = "/tmp/kalkan-models/modcls-v1.onnx"

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "kalkan_minio"
    minio_secret_key: str = "kalkan_minio_local_dev"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            grpc_port=int(os.getenv("CLASSIFIER_GRPC_PORT", "50052")),
            http_port=int(os.getenv("CLASSIFIER_HTTP_PORT", "8004")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            model_version=os.getenv("CLASSIFIER_MODEL_VERSION", "modcls-v1"),
            model_bucket=os.getenv("CLASSIFIER_MODEL_BUCKET", "kalkan-models"),
            model_key=os.getenv("CLASSIFIER_MODEL_KEY", "classifier/modcls-v1/model.onnx"),
            model_local_path=os.getenv("CLASSIFIER_MODEL_LOCAL_PATH", "/tmp/kalkan-models/modcls-v1.onnx"),
            minio_endpoint=os.getenv("MINIO_ENDPOINT", "http://localhost:9000"),
            minio_access_key=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
            minio_secret_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
        )
