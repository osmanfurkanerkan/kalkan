"""Koordinat dönüşümü (FR-A07), letterbox, IoU ve YOLO ONNX NMS testleri."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image
import pytest

from detector_svc.coords import box_to_physical_detection
from detector_svc.onnx_detector import (
    compute_iou_xyxy,
    decode_yolo_onnx_output,
    letterbox_image,
    nms_boxes,
)
from detector_svc.ports import RawBoxDetection


def test_box_to_physical_detection_exact_waterfall_mapping() -> None:
    # 433.0 MHz merkez, 250 kHz bant -> [432.875 MHz .. 433.125 MHz], 262 ms kare
    frame_start = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    raw = RawBoxDetection(class_id=2, confidence=0.91, x1=0.2, y1=0.25, x2=0.6, y2=0.75)

    det = box_to_physical_detection(
        box=raw,
        frame_start=frame_start,
        duration_ms=262,
        f_start_hz=432_875_000.0,
        f_end_hz=433_125_000.0,
        detection_id="det-1",
    )

    assert det.detection_id == "det-1"
    assert det.label_name == "sweep"
    assert det.confidence == pytest.approx(0.91)
    assert det.f_low_hz == pytest.approx(432_925_000.0)
    assert det.f_high_hz == pytest.approx(433_025_000.0)
    assert det.t_start == frame_start + timedelta(milliseconds=65.5)
    assert det.t_end == frame_start + timedelta(milliseconds=196.5)


def test_box_to_physical_detection_clamps_and_orders_coords() -> None:
    frame_start = datetime(2026, 12, 1, 10, 0, 0)  # naive UTC -> otomatik UTC olmali
    raw = RawBoxDetection(class_id=99, confidence=0.5, x1=1.2, y1=0.8, x2=-0.1, y2=0.2)

    det = box_to_physical_detection(
        box=raw,
        frame_start=frame_start,
        duration_ms=200,
        f_start_hz=1000.0,
        f_end_hz=2000.0,
    )
    assert det.label_name == "unspecified"
    assert det.f_low_hz == pytest.approx(1000.0)
    assert det.f_high_hz == pytest.approx(2000.0)
    assert det.t_start.tzinfo == timezone.utc
    assert det.t_start < det.t_end


def test_box_to_physical_detection_rejects_invalid_bounds() -> None:
    frame_start = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    raw = RawBoxDetection(class_id=0, confidence=0.8, x1=0.1, y1=0.1, x2=0.5, y2=0.5)

    with pytest.raises(ValueError):
        box_to_physical_detection(raw, frame_start, 200, f_start_hz=500.0, f_end_hz=500.0)
    with pytest.raises(ValueError):
        box_to_physical_detection(raw, frame_start, 0, f_start_hz=100.0, f_end_hz=200.0)


def test_letterbox_preserves_aspect_ratio_and_shape() -> None:
    img = Image.new("RGB", (512, 256), (10, 20, 30))
    chw, scale, pad_x, pad_y = letterbox_image(img, target_size=320)

    assert chw.shape == (1, 3, 320, 320)
    assert chw.dtype == np.float32
    assert scale == pytest.approx(320 / 512)
    assert pad_x == pytest.approx(0.0)
    assert pad_y == pytest.approx(80.0)


def test_decode_yolo_onnx_output_applies_class_aware_nms() -> None:
    # 4 koordinat + 4 sinif = 8 satir, 4 aday kutu
    raw = np.zeros((1, 8, 4), dtype=np.float32)

    # Aday 0: sinif 0 (signal), yuksek guven, kutu merkez (160, 160), boyut (64, 80)
    raw[0, :4, 0] = [160.0, 160.0, 64.0, 80.0]
    raw[0, 4, 0] = 0.92

    # Aday 1: sinif 0 ile neredeyse ayni yerde, daha dusuk guven -> NMS ile elenmeli
    raw[0, :4, 1] = [162.0, 160.0, 64.0, 80.0]
    raw[0, 4, 1] = 0.70

    # Aday 2: farkli sinif (2: sweep), ayni yerde olsa bile class-aware NMS tutmali
    raw[0, :4, 2] = [160.0, 160.0, 64.0, 80.0]
    raw[0, 6, 2] = 0.85

    # Aday 3: esik alti (0.10 < 0.25) -> elenmeli
    raw[0, :4, 3] = [50.0, 160.0, 20.0, 20.0]
    raw[0, 5, 3] = 0.10

    dets = decode_yolo_onnx_output(
        raw_out=raw,
        orig_w=512,
        orig_h=256,
        scale=320 / 512,
        pad_x=0.0,
        pad_y=80.0,
        conf_thresh=0.25,
        iou_thresh=0.45,
    )
    assert len(dets) == 2
    by_cls = {d.class_id: d for d in dets}
    assert set(by_cls.keys()) == {0, 2}
    assert by_cls[0].confidence == pytest.approx(0.92)
    assert by_cls[2].confidence == pytest.approx(0.85)
    assert 0.35 < by_cls[0].x1 < 0.45
    assert 0.55 < by_cls[0].x2 < 0.65


def test_decode_yolo_onnx_output_empty_when_below_threshold() -> None:
    raw = np.zeros((1, 8, 2), dtype=np.float32)
    raw[0, 4, 0] = 0.05
    assert decode_yolo_onnx_output(raw, 512, 256, 0.625, 0.0, 80.0, conf_thresh=0.25) == []


def test_iou_and_nms_helpers() -> None:
    a = np.array([0.0, 0.0, 1.0, 1.0])
    b = np.array([0.5, 0.0, 1.5, 1.0])
    assert compute_iou_xyxy(a, a) == pytest.approx(1.0)
    assert compute_iou_xyxy(a, b) == pytest.approx(1.0 / 3.0)
    kept = nms_boxes(np.stack([a, b]), np.array([0.9, 0.8]), iou_thresh=0.3)
    assert kept == [0]
