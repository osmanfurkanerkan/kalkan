"""Kafka üreticisi: ew.jamming.detected.v1 ve ew.jamming.cleared.v1."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from confluent_kafka import Producer
from google.protobuf.timestamp_pb2 import Timestamp

from anomaly_svc.ports import JammingClearedEvent, JammingDetectedEvent
from kalkan.common.v1 import envelope_pb2
from kalkan.ew.v1 import jamming_pb2


def _to_proto_ts(dt: datetime) -> Timestamp:
    ts = Timestamp()
    utc_dt = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    ts.FromDatetime(utc_dt)
    return ts


def build_jamming_detected_envelope(
    event: JammingDetectedEvent,
    correlation_id: str,
    causation_id: str,
    event_id: str | None = None,
) -> envelope_pb2.EventEnvelope:
    payload = jamming_pb2.JammingDetected(
        anomaly_id=event.anomaly_id,
        sensor_id=event.sensor_id,
        f_low_hz=event.f_low_hz,
        f_high_hz=event.f_high_hz,
        score=event.score,
        excess_power_db=event.excess_power_db,
        first_seen=_to_proto_ts(event.first_seen),
        evidence_detection_ids=event.evidence_detection_ids,
        detector_model_version=event.detector_model_version,
    )
    return envelope_pb2.EventEnvelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type="ew.jamming.detected.v1",
        schema_version=1,
        occurred_at=_to_proto_ts(datetime.now(timezone.utc)),
        producer="anomaly-svc",
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload.SerializeToString(),
    )


def build_jamming_cleared_envelope(
    event: JammingClearedEvent,
    correlation_id: str,
    causation_id: str,
    event_id: str | None = None,
) -> envelope_pb2.EventEnvelope:
    payload = jamming_pb2.JammingCleared(
        anomaly_id=event.anomaly_id,
        sensor_id=event.sensor_id,
        cleared_at=_to_proto_ts(event.cleared_at),
        duration_sec=max(0, int(event.duration_sec)),
    )
    return envelope_pb2.EventEnvelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type="ew.jamming.cleared.v1",
        schema_version=1,
        occurred_at=_to_proto_ts(datetime.now(timezone.utc)),
        producer="anomaly-svc",
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload.SerializeToString(),
    )


class KafkaJammingPublisher:
    def __init__(
        self,
        bootstrap_servers: str,
        topic_detected: str,
        topic_cleared: str,
    ) -> None:
        self._topic_detected = topic_detected
        self._topic_cleared = topic_cleared
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "acks": "all",
                "enable.idempotence": True,
                "client.id": "kalkan-anomaly-svc",
            }
        )

    def _produce_sync(self, topic: str, key: str, value: bytes) -> None:
        delivery_err: list[Exception] = []

        def on_delivery(err, _msg) -> None:
            if err is not None:
                delivery_err.append(RuntimeError(f"Kafka anomali yayin hatasi ({topic}): {err}"))

        self._producer.produce(
            topic=topic,
            key=key.encode("utf-8"),
            value=value,
            on_delivery=on_delivery,
        )
        remaining = self._producer.flush(timeout=10.0)
        if remaining > 0:
            raise TimeoutError(f"Kafka yayini zaman asimina ugradi ({topic})")
        if delivery_err:
            raise delivery_err[0]

    def publish_detected(
        self,
        event: JammingDetectedEvent,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        env = build_jamming_detected_envelope(event, correlation_id, causation_id)
        self._produce_sync(self._topic_detected, event.sensor_id, env.SerializeToString())

    def publish_cleared(
        self,
        event: JammingClearedEvent,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        env = build_jamming_cleared_envelope(event, correlation_id, causation_id)
        self._produce_sync(self._topic_cleared, event.sensor_id, env.SerializeToString())

    def close(self) -> None:
        self._producer.flush(timeout=5.0)
