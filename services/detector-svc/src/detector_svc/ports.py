"""Hexagonal Architecture (Port & Adapter) arayüzleri ve veri aktarım nesneleri."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class RawBoxDetection:
    """ONNX modelinin normalize [0..1] görüntü uzayındaki ham kutu çıktısı."""

    class_id: int
    confidence: float
    x1: float
    y1: float
    x2: float
    y2: float


@dataclass(frozen=True)
class PhysicalDetection:
    """Pikselden gerçek UTC zaman ve Hz frekans koordinatlarına çevrilmiş tespit (FR-A07)."""

    detection_id: str
    class_id: int
    label_name: str
    t_start: datetime
    t_end: datetime
    f_low_hz: float
    f_high_hz: float
    confidence: float
    modulation: str = ""
    modulation_confidence: float = 0.0


@dataclass(frozen=True)
class FrameDetectionsBatch:
    """Bir spektrogram karesi için yayınlanacak tespit paketi."""

    frame_id: str
    sensor_id: str
    session_id: str
    detector_model_version: str
    detections: list[PhysicalDetection]


class ObjectStorePort(Protocol):
    def get_bytes(self, bucket: str, key: str) -> bytes: ...


class DetectorEnginePort(Protocol):
    def detect_png(self, png_bytes: bytes) -> list[RawBoxDetection]: ...


class DetectionPublisherPort(Protocol):
    def publish_detections(
        self,
        batch: FrameDetectionsBatch,
        correlation_id: str,
        causation_id: str,
    ) -> None: ...


@dataclass(frozen=True)
class ModulationPrediction:
    modulation: str
    confidence: float
    model_version: str


class ClassifierClientPort(Protocol):
    def classify(
        self,
        iq_cf32: bytes,
        sample_rate_hz: float,
        bandwidth_hz: float,
        correlation_id: str,
        sensor_id: str,
        frame_id: str,
        detection_id: str,
    ) -> tuple[ModulationPrediction | None, str]: ...
