"""Ortam değişkenlerinden DSP ve STFT yapılandırması (FR-A05)."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class StftConfig:
    """[DİKKAT] Bu parametreler Faz 4'te YOLO'nun eğitildiği parametrelerle BİREBİR
    aynı olmak zorundadır; yoksa piksel -> Hz/UTC dönüşümü ve tespit doğruluğu kayar.
    """

    fft_size: int = 1024
    hop_size: int = 256
    window: str = "hann"
    db_min: float = -45.0
    db_max: float = 5.0
    image_width: int = 512
    image_height: int = 256

    def validate(self) -> None:
        if self.fft_size < 16 or (self.fft_size & (self.fft_size - 1)) != 0:
            raise ValueError("fft_size 2'nin kuvveti ve >= 16 olmalidir (or. 512, 1024)")
        if self.hop_size <= 0 or self.hop_size > self.fft_size:
            raise ValueError("hop_size 0 < hop_size <= fft_size olmalidir")
        if self.window not in {"hann", "hamming", "blackman", "rect"}:
            raise ValueError(f"Desteklenmeyen pencere fonksiyonu: {self.window}")
        if self.db_max <= self.db_min:
            raise ValueError("db_max, db_min degerinden buyuk olmalidir")
        if self.image_width <= 0 or self.image_height <= 0:
            raise ValueError("Gorsel boyutlari pozitif olmalidir")


@dataclass(frozen=True)
class Settings:
    http_port: int = 8002
    stft: StftConfig = StftConfig()

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "kalkan_minio"
    minio_secret_key: str = "kalkan_minio_local_dev"
    minio_bucket_spectrograms: str = "kalkan-spectrograms"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_group_id: str = "dsp-svc"
    kafka_topic_iq_blocks: str = "spectrum.iq.blocks.v1"
    kafka_topic_frames: str = "spectrum.frames.v1"

    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        stft = StftConfig(
            fft_size=int(os.getenv("DSP_FFT_SIZE", "1024")),
            hop_size=int(os.getenv("DSP_HOP_SIZE", "256")),
            window=os.getenv("DSP_WINDOW", "hann").lower(),
            db_min=float(os.getenv("DSP_DB_MIN", "-45.0")),
            db_max=float(os.getenv("DSP_DB_MAX", "5.0")),
            image_width=int(os.getenv("DSP_IMAGE_WIDTH", "512")),
            image_height=int(os.getenv("DSP_IMAGE_HEIGHT", "256")),
        )
        stft.validate()
        return cls(
            http_port=int(os.getenv("DSP_HTTP_PORT", "8002")),
            stft=stft,
            minio_endpoint=os.getenv("MINIO_ENDPOINT", "http://localhost:9000"),
            minio_access_key=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
            minio_secret_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
            minio_bucket_spectrograms=os.getenv("MINIO_BUCKET_SPECTROGRAMS", "kalkan-spectrograms"),
            kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
            kafka_group_id=os.getenv("KAFKA_GROUP_ID", "dsp-svc"),
            kafka_topic_iq_blocks=os.getenv("KAFKA_TOPIC_IQ_BLOCKS", "spectrum.iq.blocks.v1"),
            kafka_topic_frames=os.getenv("KAFKA_TOPIC_FRAMES", "spectrum.frames.v1"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )
