"""Altyapı arayüzleri (Ports) — birim testlerde MinIO/Kafka izolasyonu için."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class SpectrogramFrameMeta:
    frame_id: str
    sensor_id: str
    session_id: str
    source_block_id: str
    frame_start: datetime
    duration_ms: int
    f_start_hz: float
    f_end_hz: float
    fft_size: int
    hop_size: int
    image_width_px: int
    image_height_px: int
    bucket: str
    object_key: str


class ObjectStore(Protocol):
    def get_bytes(self, bucket: str, key: str) -> bytes:
        ...

    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "image/png",
    ) -> None:
        ...


class FrameEventPublisher(Protocol):
    def publish_frame_ready(
        self,
        meta: SpectrogramFrameMeta,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        ...
