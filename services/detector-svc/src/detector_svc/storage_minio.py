"""MinIO (S3) adaptörü — hem spektrogram PNG okuma hem başlangıçta ONNX model önbellekleme."""

from __future__ import annotations

from pathlib import Path

import boto3
from botocore.config import Config


class MinioObjectStore:
    def __init__(self, endpoint_url: str, access_key: str, secret_key: str) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            region_name="us-east-1",
        )

    def get_bytes(self, bucket: str, key: str) -> bytes:
        resp = self._client.get_object(Bucket=bucket, Key=key)
        return resp["Body"].read()

    def ensure_model_downloaded(self, bucket: str, key: str, local_path: str | Path) -> Path:
        """ONNX modeli yerel önbellekte yoksa MinIO'dan indirir.

        [NEDEN] Model dosyası (~10 MB) Docker imajına gömülmez; böylece modeli yeniden
        eğittiğimizde konteyneri yeniden derlemeden yalnızca DETECTOR_MODEL_KEY değiştirerek
        yeni sürümü devreye alabiliriz (FR-A11).
        """
        target = Path(local_path)
        if target.exists() and target.stat().st_size > 0:
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        data = self.get_bytes(bucket, key)
        target.write_bytes(data)
        return target
