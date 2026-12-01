"""Spektrogram normalize kutularını gerçek UTC zaman ve Hz frekans koordinatlarına çevirir (FR-A07).

[FORMÜL]
KALKAN spektrogramları (dsp-svc/stft.py) şelale (waterfall) düzenindedir:
  - Yatay eksen (x in [0, 1]) -> Frekans: f(x) = f_start_hz + x * (f_end_hz - f_start_hz)
  - Dikey eksen (y in [0, 1]) -> Zaman  : t(y) = frame_start + y * duration_ms
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

from detector_svc.ports import PhysicalDetection, RawBoxDetection

CLASS_ID_TO_NAME: dict[int, str] = {
    0: "signal",
    1: "wideband_noise",
    2: "sweep",
    3: "burst",
}


def _clamp01(val: float) -> float:
    return max(0.0, min(1.0, float(val)))


def box_to_physical_detection(
    box: RawBoxDetection,
    frame_start: datetime,
    duration_ms: int,
    f_start_hz: float,
    f_end_hz: float,
    detection_id: str | None = None,
) -> PhysicalDetection:
    """Tek bir normalize [x1, y1, x2, y2] kutusunu gerçek (t_start, t_end, f_low_hz, f_high_hz) değerine çevirir."""
    if f_end_hz <= f_start_hz:
        raise ValueError(f"Gecersiz frekans araligi: f_start_hz={f_start_hz}, f_end_hz={f_end_hz}")
    if duration_ms <= 0:
        raise ValueError(f"Gecersiz kare suresi: duration_ms={duration_ms}")

    x1 = _clamp01(box.x1)
    x2 = _clamp01(box.x2)
    y1 = _clamp01(box.y1)
    y2 = _clamp01(box.y2)
    if x2 < x1:
        x1, x2 = x2, x1
    if y2 < y1:
        y1, y2 = y2, y1

    span_hz = f_end_hz - f_start_hz
    f_low_hz = f_start_hz + x1 * span_hz
    f_high_hz = f_start_hz + x2 * span_hz

    utc_start = frame_start if frame_start.tzinfo is not None else frame_start.replace(tzinfo=timezone.utc)
    t_start = utc_start + timedelta(milliseconds=y1 * duration_ms)
    t_end = utc_start + timedelta(milliseconds=y2 * duration_ms)

    label_name = CLASS_ID_TO_NAME.get(box.class_id, "unspecified")

    return PhysicalDetection(
        detection_id=detection_id or str(uuid.uuid4()),
        class_id=box.class_id,
        label_name=label_name,
        t_start=t_start,
        t_end=t_end,
        f_low_hz=f_low_hz,
        f_high_hz=f_high_hz,
        confidence=float(box.confidence),
    )
