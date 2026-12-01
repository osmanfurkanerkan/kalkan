"""detector-svc ortam değişkeni yapılandırması (12-Factor App)."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    http_port: int = 8003
    log_level: str = "INFO"

    # Model deposu ve çıkarım parametreleri (ADR-007: servis içi ONNX Runtime)
    model_version: str = "yolo11n-v1"
    model_bucket: str = "kalkan-models"
    model_key: str = "detector/yolo11n-v1/best.onnx"
    model_local_path: str = "/tmp/kalkan-models/best.onnx"
    imgsz: int = 320
    conf_thresh: float = 0.25
    iou_thresh: float = 0.45

    # MinIO (S3) bağlantısı
    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "kalkan_minio"
    minio_secret_key: str = "kalkan_minio_local_dev"
    iq_bucket: str = "kalkan-iq"

    # Opsiyonel classifier-svc gRPC bağlantısı (NFR-09: boşsa veya çökerse akış kesilmez)
    classifier_grpc_target: str = ""
    classifier_timeout_sec: float = 0.25
    classifier_cb_failures: int = 3
    classifier_cb_recovery_sec: float = 15.0

    # Kafka tüketici & üretici ayarları
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_group_id: str = "detector-svc-v1"
    kafka_topic_frames: str = "spectrum.frames.v1"
    kafka_topic_detections: str = "spectrum.detections.v1"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            http_port=int(os.getenv("DETECTOR_HTTP_PORT", "8003")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            model_version=os.getenv("DETECTOR_MODEL_VERSION", "yolo11n-v1"),
            model_bucket=os.getenv("DETECTOR_MODEL_BUCKET", "kalkan-models"),
            model_key=os.getenv("DETECTOR_MODEL_KEY", "detector/yolo11n-v1/best.onnx"),
            model_local_path=os.getenv("DETECTOR_MODEL_LOCAL_PATH", "/tmp/kalkan-models/best.onnx"),
            imgsz=int(os.getenv("DETECTOR_IMGSZ", "320")),
            conf_thresh=float(os.getenv("DETECTOR_CONF_THRESH", "0.25")),
            iou_thresh=float(os.getenv("DETECTOR_IOU_THRESH", "0.45")),
            minio_endpoint=os.getenv("MINIO_ENDPOINT", "http://localhost:9000"),
            minio_access_key=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
            minio_secret_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
            iq_bucket=os.getenv("MINIO_BUCKET_IQ", "kalkan-iq"),
            classifier_grpc_target=os.getenv("CLASSIFIER_GRPC_TARGET", ""),
            classifier_timeout_sec=float(os.getenv("CLASSIFIER_TIMEOUT_SEC", "0.25")),
            classifier_cb_failures=int(os.getenv("CLASSIFIER_CB_FAILURES", "3")),
            classifier_cb_recovery_sec=float(os.getenv("CLASSIFIER_CB_RECOVERY_SEC", "15.0")),
            kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
            kafka_group_id=os.getenv("KAFKA_GROUP_ID", "detector-svc-v1"),
            kafka_topic_frames=os.getenv("KAFKA_TOPIC_FRAMES", "spectrum.frames.v1"),
            kafka_topic_detections=os.getenv("KAFKA_TOPIC_DETECTIONS", "spectrum.detections.v1"),
        )
