"""MinIO (S3) okuma ve yazma adaptörü."""

from __future__ import annotations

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

    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "image/png",
    ) -> None:
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
