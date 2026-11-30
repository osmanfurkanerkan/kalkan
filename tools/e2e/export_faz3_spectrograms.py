"""MinIO `kalkan-spectrograms` içindeki sensör spektrogramlarını indirip sensör başına
birleştirilmiş (4 saniyelik) görsel özet PNG'leri üretir (Faz 3 görsel doğrulama).
"""

from __future__ import annotations

import io
import os
from pathlib import Path
import boto3
from botocore.config import Config
from PIL import Image


def main() -> None:
    out_dir = Path(os.getenv("OUT_DIR", "/out"))
    out_dir.mkdir(parents=True, exist_ok=True)

    s3 = boto3.client(
        "s3",
        endpoint_url=os.getenv("MINIO_ENDPOINT", "http://minio:9000"),
        aws_access_key_id=os.getenv("MINIO_ROOT_USER", "kalkan_minio"),
        aws_secret_access_key=os.getenv("MINIO_ROOT_PASS", "kalkan_minio_local_dev"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )

    resp = s3.list_objects_v2(Bucket="kalkan-spectrograms", Prefix="frames/")
    items = resp.get("Contents", [])

    # Sensör -> en son oturumun tüm karelerini (LastModified sırasıyla) grupla
    by_sensor_session: dict[tuple[str, str], list[dict]] = {}
    for obj in items:
        parts = obj["Key"].split("/")  # frames/<sensor>/<session>/<frame>.png
        if len(parts) < 4:
            continue
        by_sensor_session.setdefault((parts[1], parts[2]), []).append(obj)

    # Her sensör için en çok kareye sahip (veya en yeni) oturumu seç ve dikey birleştir
    picked: dict[str, list[dict]] = {}
    for (sensor, _sess), objs in sorted(
        by_sensor_session.items(), key=lambda kv: max(o["LastModified"] for o in kv[1])
    ):
        picked[sensor] = sorted(objs, key=lambda o: o["LastModified"])

    for sensor, objs in sorted(picked.items()):
        imgs = []
        for o in objs:
            data = s3.get_object(Bucket="kalkan-spectrograms", Key=o["Key"])["Body"].read()
            imgs.append(Image.open(io.BytesIO(data)).convert("RGB"))
        if not imgs:
            continue
        # Tek bir örnek kareyi kaydet
        imgs[len(imgs) // 2].save(out_dir / f"{sensor}_single_frame.png")
        # Tüm kareleri dikey (zaman akışı) birleştirip 512x640 net özet PNG üret
        w = imgs[0].width
        strip = Image.new("RGB", (w, sum(im.height for im in imgs)))
        y = 0
        for im in imgs:
            strip.paste(im, (0, y))
            y += im.height
        strip.resize((640, 512), Image.Resampling.BILINEAR).save(out_dir / f"{sensor}_full_4s_spectrogram.png")
        print(f"OK: {sensor} -> {len(imgs)} kare birlestirildi -> {sensor}_full_4s_spectrogram.png")


if __name__ == "__main__":
    main()
