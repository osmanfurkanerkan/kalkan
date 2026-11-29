"""sensor-ingest çekirdek iş akışı (Application Service)."""

from __future__ import annotations

from collections.abc import Iterable
import logging
import time

from sensor_ingest.domain import BlockAccumulator, IqBlock, IqChunk, StreamSummary
from sensor_ingest.metrics import IngestMetrics
from sensor_ingest.ports import EventPublisher, ObjectStore

logger = logging.getLogger("sensor_ingest")


class IngestService:
    """Gelen IQ akışını bloklar, MinIO'ya yazar ve Kafka'ya claim-check olayı basar."""

    def __init__(
        self,
        store: ObjectStore,
        publisher: EventPublisher,
        bucket: str,
        block_samples: int,
        metrics: IngestMetrics | None = None,
    ) -> None:
        self._store = store
        self._publisher = publisher
        self._bucket = bucket
        self._block_samples = block_samples
        self._metrics = metrics or IngestMetrics()

    def ingest_stream(
        self,
        chunks: Iterable[IqChunk],
        correlation_id: str,
    ) -> StreamSummary:
        accumulator = BlockAccumulator(block_samples=self._block_samples)
        sensor_id = ""
        session_id = ""
        blocks_stored = 0
        total_samples = 0

        for chunk in chunks:
            if not sensor_id:
                sensor_id = chunk.sensor_id
                session_id = chunk.session_id
            total_samples += chunk.sample_count
            self._metrics.samples_ingested_total.labels(sensor_id=chunk.sensor_id).inc(
                chunk.sample_count
            )

            ready_blocks = accumulator.push(chunk)
            for block in ready_blocks:
                self._persist_and_publish(block, correlation_id)
                blocks_stored += 1

        # Akış sonunda tamponda kalan artık örnekleri de kaybetmeden kaydet
        tail_block = accumulator.flush()
        if tail_block is not None:
            self._persist_and_publish(tail_block, correlation_id)
            blocks_stored += 1

        return StreamSummary(
            sensor_id=sensor_id,
            session_id=session_id,
            blocks_stored=blocks_stored,
            total_samples=total_samples,
        )

    def _persist_and_publish(self, block: IqBlock, correlation_id: str) -> None:
        started = time.perf_counter()

        # [DİKKAT] Sıra KRİTİKTİR (Claim-Check garantisi):
        # Önce ham IQ bloğu MinIO'ya yazılır. Bu adım hata verirse Kafka'ya ASLA olay
        # yayınlanmaz; aksi hâlde `dsp-svc` MinIO'da var olmayan bir dosyayı okumaya çalışır.
        try:
            self._store.put_bytes(
                bucket=self._bucket,
                key=block.object_key,
                data=block.payload_bytes,
                content_type="application/octet-stream",
            )
        except Exception:
            self._metrics.errors_total.labels(stage="minio_put").inc()
            logger.exception(
                "MinIO yazma basarisiz; Kafka olayi yayinlanmadi",
                extra={"correlation_id": correlation_id, "sensor_id": block.sensor_id},
            )
            raise

        try:
            self._publisher.publish_iq_block_stored(
                block=block,
                bucket=self._bucket,
                correlation_id=correlation_id,
            )
        except Exception:
            self._metrics.errors_total.labels(stage="kafka_publish").inc()
            logger.exception(
                "Kafka olay yayini basarisiz",
                extra={"correlation_id": correlation_id, "sensor_id": block.sensor_id},
            )
            raise

        elapsed = time.perf_counter() - started
        self._metrics.block_persist_seconds.observe(elapsed)
        self._metrics.blocks_stored_total.labels(sensor_id=block.sensor_id).inc()
        self._metrics.bytes_stored_total.labels(sensor_id=block.sensor_id).inc(block.byte_size)
