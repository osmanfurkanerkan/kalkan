"""Altyapı bağımlılıkları için arayüzler (Ports / Dependency Inversion).

[ÖĞREN] Çekirdek iş mantığı doğrudan MinIO veya Kafka sınıflarına değil bu arayüzlere
bağlanır. Böylece birim testlerde gerçek Docker konteyneri açmadan sahte (fake/stub)
depolarla hata senaryolarını (ör. MinIO çökmesi) milisaniyeler içinde test edebiliriz.
"""

from __future__ import annotations

from typing import Protocol

from sensor_ingest.domain import IqBlock


class ObjectStore(Protocol):
    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        """Ham ikili veriyi nesne deposuna yazar."""
        ...


class EventPublisher(Protocol):
    def publish_iq_block_stored(
        self,
        block: IqBlock,
        bucket: str,
        correlation_id: str,
    ) -> None:
        """MinIO'ya yazılan bloğun claim-check olayını Kafka'ya yayınlar."""
        ...
