"""Saf ONNX Runtime YOLO11n çıkarım motoru (ADR-007 — PyTorch bağımlılığı yok).

[NEDEN] `ml/evaluation/eval_detector.py` ile birebir aynı letterbox, ölçekleme ve
class-aware NMS matematiğini kullanarak eğitim/değerlendirme ve canlı servis arasında
sıfır sapma (train/serve parity) garanti ediyoruz.
"""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

from detector_svc.ports import RawBoxDetection


def letterbox_image(img: Image.Image, target_size: int = 320) -> tuple[np.ndarray, float, float, float]:
    """Görüntüyü en-boy oranını koruyarak kare (target_size x target_size) tuvale yerleştirir."""
    orig_w, orig_h = img.size
    scale = min(target_size / orig_w, target_size / orig_h)
    new_w = int(round(orig_w * scale))
    new_h = int(round(orig_h * scale))
    resized = img.resize((new_w, new_h), Image.Resampling.BILINEAR)

    pad_x = (target_size - new_w) / 2.0
    pad_y = (target_size - new_h) / 2.0
    canvas = Image.new("RGB", (target_size, target_size), (114, 114, 114))
    canvas.paste(resized, (int(round(pad_x)), int(round(pad_y))))

    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    chw = np.transpose(arr, (2, 0, 1))[None, ...]  # [1, 3, H, W]
    return chw, scale, pad_x, pad_y


def compute_iou_xyxy(box_a: np.ndarray, box_b: np.ndarray) -> float:
    """[FORMÜL] IoU = Kesişim Alanı / Birleşim Alanı (0.0 .. 1.0)."""
    x1 = max(float(box_a[0]), float(box_b[0]))
    y1 = max(float(box_a[1]), float(box_b[1]))
    x2 = min(float(box_a[2]), float(box_b[2]))
    y2 = min(float(box_a[3]), float(box_b[3]))
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, float(box_a[2] - box_a[0])) * max(0.0, float(box_a[3] - box_a[1]))
    area_b = max(0.0, float(box_b[2] - box_b[0])) * max(0.0, float(box_b[3] - box_b[1]))
    union = area_a + area_b - inter
    return inter / union if union > 1e-12 else 0.0


def nms_boxes(boxes: np.ndarray, scores: np.ndarray, iou_thresh: float = 0.45) -> list[int]:
    """Çakışan kutulardan yalnızca en yüksek güven skorlu olanı tutar (Non-Maximum Suppression)."""
    order = np.argsort(-scores)
    keep: list[int] = []
    while len(order) > 0:
        i = int(order[0])
        keep.append(i)
        if len(order) == 1:
            break
        rest = order[1:]
        ious = np.array([compute_iou_xyxy(boxes[i], boxes[int(j)]) for j in rest])
        order = rest[ious <= iou_thresh]
    return keep


def decode_yolo_onnx_output(
    raw_out: np.ndarray,
    orig_w: int,
    orig_h: int,
    scale: float,
    pad_x: float,
    pad_y: float,
    conf_thresh: float = 0.25,
    iou_thresh: float = 0.45,
) -> list[RawBoxDetection]:
    """Ultralytics YOLO11 ONNX `[1, 4+C, N]` çıktısını normalize kutu listesine çevirir."""
    preds = raw_out[0].T  # [N, 4+C]
    xywh = preds[:, :4]
    cls_scores = preds[:, 4:]
    cls_ids = np.argmax(cls_scores, axis=1)
    confs = cls_scores[np.arange(len(cls_ids)), cls_ids]

    mask = confs >= conf_thresh
    if not np.any(mask):
        return []

    xywh = xywh[mask]
    cls_ids = cls_ids[mask]
    confs = confs[mask]

    # Letterbox piksel [cx, cy, w, h] -> orijinal görüntü normalize [x1, y1, x2, y2]
    x1 = np.clip(((xywh[:, 0] - xywh[:, 2] / 2.0) - pad_x) / scale / orig_w, 0.0, 1.0)
    y1 = np.clip(((xywh[:, 1] - xywh[:, 3] / 2.0) - pad_y) / scale / orig_h, 0.0, 1.0)
    x2 = np.clip(((xywh[:, 0] + xywh[:, 2] / 2.0) - pad_x) / scale / orig_w, 0.0, 1.0)
    y2 = np.clip(((xywh[:, 1] + xywh[:, 3] / 2.0) - pad_y) / scale / orig_h, 0.0, 1.0)
    boxes = np.stack([x1, y1, x2, y2], axis=1)

    results: list[RawBoxDetection] = []
    for c in np.unique(cls_ids):
        c_idx = np.where(cls_ids == c)[0]
        kept = nms_boxes(boxes[c_idx], confs[c_idx], iou_thresh=iou_thresh)
        for k in kept:
            idx = int(c_idx[k])
            b = boxes[idx]
            results.append(
                RawBoxDetection(
                    class_id=int(c),
                    confidence=float(confs[idx]),
                    x1=float(b[0]),
                    y1=float(b[1]),
                    x2=float(b[2]),
                    y2=float(b[3]),
                )
            )
    return results


class OnnxYoloDetector:
    """Tek bir ONNX Runtime CPU oturumu üzerinden spektrogram PNG çıkarımı yapar."""

    def __init__(
        self,
        model_path: str | Path,
        imgsz: int = 320,
        conf_thresh: float = 0.25,
        iou_thresh: float = 0.45,
    ) -> None:
        self._imgsz = imgsz
        self._conf_thresh = conf_thresh
        self._iou_thresh = iou_thresh

        # [NEDEN] Tek konteynerde aşırı CPU iş parçacığı (thread contention) oluşmasın diye
        #         intra_op_num_threads makul sınırda tutulur; uç cihazlarda da bellek/sıcaklık dengelenir.
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_name = self._session.get_inputs()[0].name

    def detect_png(self, png_bytes: bytes) -> list[RawBoxDetection]:
        img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        orig_w, orig_h = img.size
        chw, scale, pad_x, pad_y = letterbox_image(img, target_size=self._imgsz)
        raw_out = self._session.run(None, {self._input_name: chw})[0]
        return decode_yolo_onnx_output(
            raw_out=raw_out,
            orig_w=orig_w,
            orig_h=orig_h,
            scale=scale,
            pad_x=pad_x,
            pad_y=pad_y,
            conf_thresh=self._conf_thresh,
            iou_thresh=self._iou_thresh,
        )
