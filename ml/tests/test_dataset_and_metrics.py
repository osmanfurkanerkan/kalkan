"""ML veri üretimi, YOLO kutu koordinat dönüşümü ve IoU/AP@0.5 birim testleri."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest

from datasets.generate_yolo_dataset import CLASS_NAMES, generate_dataset, time_freq_to_yolo_box
from evaluation.eval_detector import compute_ap_at_iou, compute_iou_xyxy, nms_boxes


def test_time_freq_to_yolo_box_matches_fftshift_axis() -> None:
    # f_offset = +50 kHz, bw = 20 kHz, fs = 250 kHz -> [40k..60k] -> x = [0.66..0.74] -> xc = 0.70, w = 0.08
    box = time_freq_to_yolo_box(
        class_id=0,
        t_start=0.05,
        t_end=0.15,
        duration_sec=0.20,
        freq_offset_hz=50_000.0,
        bandwidth_hz=20_000.0,
        sample_rate_hz=250_000.0,
    )
    assert box.class_id == 0
    assert box.x_center == pytest.approx(0.70, abs=1e-6)
    assert box.width == pytest.approx(0.08, abs=1e-6)
    assert box.y_center == pytest.approx(0.50, abs=1e-6)
    assert box.height == pytest.approx(0.50, abs=1e-6)


def test_iou_nms_and_ap_calculation() -> None:
    a = np.array([0.0, 0.0, 0.5, 0.5])
    b = np.array([0.0, 0.0, 0.5, 0.5])
    c = np.array([0.5, 0.5, 1.0, 1.0])
    assert compute_iou_xyxy(a, b) == pytest.approx(1.0)
    assert compute_iou_xyxy(a, c) == pytest.approx(0.0)

    kept = nms_boxes(np.array([a, b, c]), np.array([0.9, 0.7, 0.8]), iou_thresh=0.45)
    assert kept == [0, 2]

    preds = {"img1": [(0, 0.95, a)]}
    gts = {"img1": [(0, b)]}
    assert compute_ap_at_iou(preds, gts, class_id=0, iou_thresh=0.5) == pytest.approx(1.0)


def test_small_dataset_generation_creates_balanced_splits_and_yaml(tmp_path: Path) -> None:
    yaml_path = generate_dataset(tmp_path / "ds", n_train=6, n_val=3, n_test=3, seed=7)
    assert yaml_path.exists()
    assert len(list((tmp_path / "ds" / "images" / "train").glob("*.png"))) == 6
    assert len(list((tmp_path / "ds" / "labels" / "test").glob("*.txt"))) == 3
    assert len(CLASS_NAMES) == 4
