"""Kafka tüketicisi (spectrum.iq.blocks.v1) ve üreticisi (spectrum.frames.v1)."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from confluent_kafka import Producer
from google.protobuf.timestamp_pb2 import Timestamp

from dsp_svc.ports import SpectrogramFrameMeta
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2


def _to_proto_ts(dt: datetime) -> Timestamp:
    ts = Timestamp()
    utc_dt = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    ts.FromDatetime(utc_dt)
    return ts


def build_frame_ready_envelope(
    meta: SpectrogramFrameMeta,
    correlation_id: str,
    causation_id: str,
    event_id: str | None = None,
) -> envelope_pb2.EventEnvelope:
    """SpectrogramFrameReady olayını ortak EventEnvelope içine sarar.

    [ÖĞREN] `correlation_id` iş akışının tamamında aynen taşınır; `causation_id` ise
    bu spektrograma doğrudan sebep olan `IqBlockStored` olayının `event_id`'sidir.
    """
    payload_msg = spectrum_pb2.SpectrogramFrameReady(
        frame_id=meta.frame_id,
        sensor_id=meta.sensor_id,
        session_id=meta.session_id,
        source_block_id=meta.source_block_id,
        frame_start=_to_proto_ts(meta.frame_start),
        duration_ms=meta.duration_ms,
        f_start_hz=meta.f_start_hz,
        f_end_hz=meta.f_end_hz,
        fft_size=meta.fft_size,
        hop_size=meta.hop_size,
        image_width_px=meta.image_width_px,
        image_height_px=meta.image_height_px,
        bucket=meta.bucket,
        object_key=meta.object_key,
    )
    return envelope_pb2.EventEnvelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type="spectrum.frames.v1",
        schema_version=1,
        occurred_at=_to_proto_ts(datetime.now(timezone.utc)),
        producer="dsp-svc",
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload_msg.SerializeToString(),
    )


class KafkaFramePublisher:
    def __init__(self, bootstrap_servers: str, topic: str) -> None:
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "acks": "all",
                "enable.idempotence": True,
                "client.id": "kalkan-dsp-svc",
            }
        )

    def publish_frame_ready(
        self,
        meta: SpectrogramFrameMeta,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        env = build_frame_ready_envelope(
            meta=meta,
            correlation_id=correlation_id,
            causation_id=causation_id,
        )
        delivery_err: list[Exception] = []

        def on_delivery(err, _msg) -> None:
            if err is not None:
                delivery_err.append(RuntimeError(f"Kafka frame yayin hatasi: {err}"))

        # [NEDEN] Partition key = sensor_id -> aynı sensörün spektrogramları sırayla akar.
        self._producer.produce(
            topic=self._topic,
            key=meta.sensor_id.encode("utf-8"),
            value=env.SerializeToString(),
            on_delivery=on_delivery,
        )
        remaining = self._producer.flush(timeout=10.0)
        if remaining > 0:
            raise TimeoutError("Kafka frame yayini zaman asimina ugradi")
        if delivery_err:
            raise delivery_err[0]

    def close(self) -> None:
        self._producer.flush(timeout=5.0)
