"""Kafka olay yayıncısı: EventEnvelope + IqBlockStored (Protobuf)."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from confluent_kafka import Producer
from google.protobuf.timestamp_pb2 import Timestamp

from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import ingest_pb2
from sensor_ingest.domain import IqBlock


def _to_proto_timestamp(dt: datetime) -> Timestamp:
    ts = Timestamp()
    utc_dt = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    ts.FromDatetime(utc_dt)
    return ts


def build_iq_block_envelope(
    block: IqBlock,
    bucket: str,
    correlation_id: str,
    event_id: str | None = None,
) -> envelope_pb2.EventEnvelope:
    """IqBlock domain nesnesini ortak EventEnvelope içine sarılmış Protobuf mesajına çevirir."""
    payload_msg = ingest_pb2.IqBlockStored(
        sensor_id=block.sensor_id,
        session_id=block.session_id,
        block_id=block.block_id,
        start_ts=_to_proto_timestamp(block.start_ts),
        duration_ms=block.duration_ms,
        center_freq_hz=block.center_freq_hz,
        sample_rate_hz=block.sample_rate_hz,
        sample_count=block.sample_count,
        bucket=bucket,
        object_key=block.object_key,
        byte_size=block.byte_size,
    )

    return envelope_pb2.EventEnvelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type="spectrum.iq.blocks.v1",
        schema_version=1,
        occurred_at=_to_proto_timestamp(datetime.now(timezone.utc)),
        producer="sensor-ingest",
        correlation_id=correlation_id,
        causation_id="",
        payload=payload_msg.SerializeToString(),
    )


class KafkaEventPublisher:
    """`spectrum.iq.blocks.v1` topic'ine Protobuf EventEnvelope yayınlar."""

    def __init__(self, bootstrap_servers: str, topic: str) -> None:
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                # [NEDEN] acks=all ve enable.idempotence=true ile broker tarafında mesaj kaybı
                #         ve ağ tekrarında çift yazma riski en aza indirilir.
                "acks": "all",
                "enable.idempotence": True,
                "client.id": "kalkan-sensor-ingest",
            }
        )

    def publish_iq_block_stored(
        self,
        block: IqBlock,
        bucket: str,
        correlation_id: str,
    ) -> None:
        envelope = build_iq_block_envelope(
            block=block,
            bucket=bucket,
            correlation_id=correlation_id,
        )
        delivery_error: list[Exception] = []

        def on_delivery(err, _msg) -> None:
            if err is not None:
                delivery_error.append(RuntimeError(f"Kafka teslim hatasi: {err}"))

        # [NEDEN] Partition key = sensor_id. Kafka aynı key'e sahip tüm mesajları
        #         aynı partition'a yazar; böylece bir sensörün bloklarının zaman sırası bozulmaz.
        self._producer.produce(
            topic=self._topic,
            key=block.sensor_id.encode("utf-8"),
            value=envelope.SerializeToString(),
            on_delivery=on_delivery,
        )
        remaining = self._producer.flush(timeout=10.0)
        if remaining > 0:
            raise TimeoutError("Kafka mesaj teslimi zaman asimina ugradi")
        if delivery_error:
            raise delivery_error[0]

    def close(self) -> None:
        self._producer.flush(timeout=5.0)
