"""Faz 4 — Ultralytics YOLO11n Eğitimi ve ONNX Dışa Aktarımı (ADR-006, ADR-007).

[NEDEN] Modeli PyTorch/Ultralytics ile eğitip hemen `.onnx` biçimine çeviriyoruz;
üretim servisi `detector-svc` yalnızca hafif ONNX Runtime ile bu dosyayı yükler.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import time

from ultralytics import YOLO


def upload_to_minio(local_onnx: Path, model_version: str) -> str:
    import boto3
    from botocore.config import Config

    s3 = boto3.client(
        "s3",
        endpoint_url=os.getenv("MINIO_ENDPOINT", "http://minio:9000"),
        aws_access_key_id=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
        aws_secret_access_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )
    key = f"detector/{model_version}/best.onnx"
    s3.upload_file(str(local_onnx), "kalkan-models", key)
    return f"s3://kalkan-models/{key}"


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN YOLO11n eğitim ve ONNX dışa aktarım betiği")
    parser.add_argument("--data", default="ml/datasets/generated/yolo_v1/dataset.yaml")
    parser.add_argument("--model", default="yolo11n.pt")
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--imgsz", type=int, default=320)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--out-dir", default="ml/artifacts/yolo11n-v1")
    parser.add_argument("--model-version", default="yolo11n-v1")
    parser.add_argument("--upload-minio", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    model = YOLO(args.model)
    train_results = model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device="cpu",
        workers=2,
        project=str(out_dir / "runs"),
        name="train",
        exist_ok=True,
        # [NEDEN] Spektrogramda dikey/yatay rastgele çevirme ve mozaik zaman/frekans geometrisini
        #         bozabildiği için bu artırımları kontrollü/kapalı tutuyoruz.
        fliplr=0.0,
        flipud=0.0,
        mosaic=0.0,
        hsv_h=0.0,
        hsv_s=0.0,
        hsv_v=0.1,
        verbose=True,
    )
    train_sec = time.perf_counter() - t0

    best_pt = Path(train_results.save_dir) / "weights" / "best.pt"
    best_model = YOLO(str(best_pt))
    exported_path = Path(
        best_model.export(format="onnx", imgsz=args.imgsz, opset=17, simplify=False)
    )
    target_onnx = out_dir / "best.onnx"
    shutil.copy2(exported_path, target_onnx)

    minio_uri = None
    if args.upload_minio:
        minio_uri = upload_to_minio(target_onnx, args.model_version)

    summary = {
        "model_version": args.model_version,
        "base_weights": args.model,
        "epochs": args.epochs,
        "imgsz": args.imgsz,
        "train_elapsed_sec": round(train_sec, 2),
        "onnx_path": str(target_onnx),
        "onnx_size_mb": round(target_onnx.stat().st_size / (1024 * 1024), 2),
        "minio_uri": minio_uri,
    }
    (out_dir / "train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
