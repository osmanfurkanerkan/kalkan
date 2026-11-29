"""Ortam değişkenlerinden servis yapılandırması (12-Factor App ilkesi)."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    """[NEDEN] Tüm adres, port ve şifreler koda gömülmez; ortam değişkeninden okunur.
    Böylece aynı Docker imajı yerelde, CI'da ve Kubernetes'te kod değişmeden çalışır.
    """

    grpc_port: int = 50051
    http_port: int = 8001
    # [FORMÜL] 65536 IQ örneği * 8 byte (complex64) = 512 KiB / blok.
    # 2 MS/s örnekleme hızında 1 blok ≈ 32.8 ms sürer.
    block_samples: int = 65536

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "kalkan_minio"
    minio_secret_key: str = "kalkan_minio_local_dev"
    minio_bucket: str = "kalkan-iq"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic_iq_blocks: str = "spectrum.iq.blocks.v1"

    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            grpc_port=int(os.getenv("INGEST_GRPC_PORT", "50051")),
            http_port=int(os.getenv("INGEST_HTTP_PORT", "8001")),
            block_samples=int(os.getenv("INGEST_BLOCK_SAMPLES", "65536")),
            minio_endpoint=os.getenv("MINIO_ENDPOINT", "http://localhost:9000"),
            minio_access_key=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
            minio_secret_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
            minio_bucket=os.getenv("MINIO_BUCKET_IQ", "kalkan-iq"),
            kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
            kafka_topic_iq_blocks=os.getenv("KAFKA_TOPIC_IQ_BLOCKS", "spectrum.iq.blocks.v1"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )
