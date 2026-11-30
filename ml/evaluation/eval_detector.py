"""Faz 4 — Saf ONNX Runtime Değerlendirici (IoU, mAP@0.5, SNR Kırılımı ve Çıkarım Hızı).

[NEDEN] Modeli PyTorch yerine üretimde kullanacağımız ONNX Runtime motoruyla değerlendiriyoruz;
böylece NFR-04 (mAP@0.5 >= 0.80) ve çıkarım gecikmesi doğrudan üretim koşullarını yansıtır.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
import numpy as np
import onnxruntime as ort
from PIL import Image

from datasets.generate_yolo_dataset import CLASS_NAMES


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
) -> list[tuple[int, float, np.ndarray]]:
    """Ultralytics YOLO11 ONNX çıktısını `[1, 4+C, N]` -> normalize `[x1, y1, x2, y2]` listesine çevirir."""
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

    results: list[tuple[int, float, np.ndarray]] = []
    for c in np.unique(cls_ids):
        c_idx = np.where(cls_ids == c)[0]
        kept = nms_boxes(boxes[c_idx], confs[c_idx], iou_thresh=iou_thresh)
        for k in kept:
            idx = int(c_idx[k])
            results.append((int(c), float(confs[idx]), boxes[idx]))
    return results


def compute_ap_at_iou(
    preds_by_img: dict[str, list[tuple[int, float, np.ndarray]]],
    gts_by_img: dict[str, list[tuple[int, np.ndarray]]],
    class_id: int,
    iou_thresh: float = 0.50,
) -> float:
    """Tek bir sınıf için tüm noktalı ortalama kesinlik (AP@0.5) hesaplar."""
    flat_preds: list[tuple[str, float, np.ndarray]] = []
    gt_map: dict[str, list[tuple[np.ndarray, bool]]] = {}
    total_gt = 0

    for img_id, gt_list in gts_by_img.items():
        cls_gts = [(box, False) for cid, box in gt_list if cid == class_id]
        gt_map[img_id] = cls_gts
        total_gt += len(cls_gts)
        for cid, conf, box in preds_by_img.get(img_id, []):
            if cid == class_id:
                flat_preds.append((img_id, conf, box))

    if total_gt == 0:
        return 1.0
    if not flat_preds:
        return 0.0

    flat_preds.sort(key=lambda x: -x[1])
    tp = np.zeros(len(flat_preds), dtype=np.float64)
    fp = np.zeros(len(flat_preds), dtype=np.float64)

    for i, (img_id, _conf, pbox) in enumerate(flat_preds):
        candidates = gt_map.get(img_id, [])
        best_iou = 0.0
        best_j = -1
        for j, (gbox, matched) in enumerate(candidates):
            if matched:
                continue
            iou = compute_iou_xyxy(pbox, gbox)
            if iou > best_iou:
                best_iou = iou
                best_j = j
        if best_iou >= iou_thresh and best_j >= 0:
            tp[i] = 1.0
            candidates[best_j] = (candidates[best_j][0], True)
        else:
            fp[i] = 1.0

    cum_tp = np.cumsum(tp)
    cum_fp = np.cumsum(fp)
    recalls = cum_tp / total_gt
    precisions = cum_tp / np.maximum(cum_tp + cum_fp, 1e-12)

    # VOC/COCO tekdüze zarf (monotonic precision envelope) altında alan integrali
    mrec = np.concatenate(([0.0], recalls, [1.0]))
    mpre = np.concatenate(([0.0], precisions, [0.0]))
    for idx in range(len(mpre) - 2, -1, -1):
        mpre[idx] = max(mpre[idx], mpre[idx + 1])
    change = np.where(mrec[1:] != mrec[:-1])[0]
    return float(np.sum((mrec[change + 1] - mrec[change]) * mpre[change + 1]))


def _load_gt_file(label_path: Path) -> list[tuple[int, np.ndarray]]:
    out: list[tuple[int, np.ndarray]] = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        parts = line.split()
        cid = int(parts[0])
        xc, yc, w, h = map(float, parts[1:5])
        box = np.array([xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2], dtype=np.float64)
        out.append((cid, box))
    return out


def evaluate_onnx(onnx_path: Path, dataset_dir: Path, imgsz: int = 320, conf_thresh: float = 0.25) -> dict:
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name

    meta_rows = [
        json.loads(line)
        for line in (dataset_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    test_rows = [r for r in meta_rows if r["split"] == "test"]

    preds_all: dict[str, list[tuple[int, float, np.ndarray]]] = {}
    gts_all: dict[str, list[tuple[int, np.ndarray]]] = {}
    buckets: dict[str, list[str]] = {}
    latencies_ms: list[float] = []

    for row in test_rows:
        stem = row["stem"]
        img = Image.open(row["image"]).convert("RGB")
        orig_w, orig_h = img.size
        chw, scale, pad_x, pad_y = letterbox_image(img, target_size=imgsz)

        t0 = time.perf_counter()
        raw_out = session.run(None, {input_name: chw})[0]
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        preds_all[stem] = decode_yolo_onnx_output(raw_out, orig_w, orig_h, scale, pad_x, pad_y, conf_thresh)
        gts_all[stem] = _load_gt_file(Path(row["label"]))
        buckets.setdefault(row["snr_bucket"], []).append(stem)

    per_class_ap = {
        name: round(compute_ap_at_iou(preds_all, gts_all, cid, 0.50), 4)
        for cid, name in enumerate(CLASS_NAMES)
    }
    overall_map50 = round(float(np.mean(list(per_class_ap.values()))), 4)

    snr_breakdown: dict[str, float] = {}
    for bucket, stems in sorted(buckets.items()):
        sub_p = {s: preds_all[s] for s in stems}
        sub_g = {s: gts_all[s] for s in stems}
        aps = [compute_ap_at_iou(sub_p, sub_g, cid, 0.50) for cid in range(len(CLASS_NAMES))]
        snr_breakdown[bucket] = round(float(np.mean(aps)), 4)

    lat_arr = np.array(latencies_ms)
    return {
        "test_images": len(test_rows),
        "imgsz": imgsz,
        "conf_thresh": conf_thresh,
        "overall_mAP50": overall_map50,
        "nfr04_target": 0.80,
        "nfr04_passed": overall_map50 >= 0.80,
        "per_class_AP50": per_class_ap,
        "snr_bucket_mAP50": snr_breakdown,
        "onnx_inference_ms": {
            "mean": round(float(np.mean(lat_arr)), 2),
            "p50": round(float(np.percentile(lat_arr, 50)), 2),
            "p95": round(float(np.percentile(lat_arr, 95)), 2),
            "fps": round(1000.0 / max(float(np.mean(lat_arr)), 1e-6), 1),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN ONNX Runtime YOLO değerlendirme betiği")
    parser.add_argument("--onnx", default="ml/artifacts/yolo11n-v1/best.onnx")
    parser.add_argument("--dataset", default="ml/datasets/generated/yolo_v1")
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--out-json", default="ml/artifacts/yolo11n-v1/eval_report.json")
    args = parser.parse_args()

    report = evaluate_onnx(Path(args.onnx), Path(args.dataset), imgsz=args.imgsz, conf_thresh=args.conf)
    Path(args.out_json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
