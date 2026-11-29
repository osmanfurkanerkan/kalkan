"""MinIO (S3 uyumlu) nesne deposu adaptörü."""

from __future__ import annotations

import boto3
from botocore.config import Config


class MinioObjectStore:
    """Ham IQ bloklarını S3 API üzerinden MinIO `kalkan-iq` bucket'ına yazar."""

    def __init__(self, endpoint_url: str, access_key: str, secret_key: str) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            # [NEDEN] MinIO path-style URL (http://minio:9000/bucket/key) ve S3v4 imzası kullanır.
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            region_name="us-east-1",
        )

    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
