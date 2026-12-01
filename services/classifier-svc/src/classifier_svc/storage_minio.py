"""MinIO'dan ONNX modülasyon modelini indirip yerel diskte önbellekler."""

from __future__ import annotations

from pathlib import Path

import boto3
from botocore.config import Config


class MinioModelLoader:
    def __init__(self, endpoint_url: str, access_key: str, secret_key: str) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            region_name="us-east-1",
        )

    def ensure_model_downloaded(self, bucket: str, key: str, local_path: str | Path) -> Path:
        target = Path(local_path)
        if target.exists() and target.stat().st_size > 0:
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        resp = self._client.get_object(Bucket=bucket, Key=key)
        target.write_bytes(resp["Body"].read())
        return target
