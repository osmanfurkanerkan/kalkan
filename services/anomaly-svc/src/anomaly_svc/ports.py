"""Hexagonal Architecture port arayüzleri ve anomali veri yapıları."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class WindowSample:
    frame_id: str
    hit: bool
    confidence: float
    detection_id: str
    f_low_hz: float
    f_high_hz: float
    observed_at_iso: str


@dataclass(frozen=True)
class ActiveAnomalyState:
    anomaly_id: str
    sensor_id: str
    band_bucket: str
    f_low_hz: float
    f_high_hz: float
    first_seen_iso: str
    clean_streak: int
    detector_model_version: str


@dataclass(frozen=True)
class JammingDetectedEvent:
    anomaly_id: str
    sensor_id: str
    f_low_hz: float
    f_high_hz: float
    score: float
    excess_power_db: float
    first_seen: datetime
    evidence_detection_ids: list[str]
    detector_model_version: str


@dataclass(frozen=True)
class JammingClearedEvent:
    anomaly_id: str
    sensor_id: str
    cleared_at: datetime
    duration_sec: int


class AnomalyStateStorePort(Protocol):
    def append_window_sample(
        self,
        sensor_id: str,
        band_bucket: str,
        sample: WindowSample,
        max_len: int,
        ttl_sec: int,
    ) -> list[WindowSample]: ...

    def list_tracked_buckets(self, sensor_id: str) -> set[str]: ...

    def get_active(self, sensor_id: str, band_bucket: str) -> ActiveAnomalyState | None: ...

    def save_active(self, state: ActiveAnomalyState, ttl_sec: int) -> None: ...

    def delete_active(self, sensor_id: str, band_bucket: str) -> None: ...


class JammingPublisherPort(Protocol):
    def publish_detected(
        self,
        event: JammingDetectedEvent,
        correlation_id: str,
        causation_id: str,
    ) -> None: ...

    def publish_cleared(
        self,
        event: JammingClearedEvent,
        correlation_id: str,
        causation_id: str,
    ) -> None: ...
