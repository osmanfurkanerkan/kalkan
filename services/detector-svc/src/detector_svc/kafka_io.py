"""Kafka üreticisi (spectrum.detections.v1) ve Protobuf EventEnvelope sarıcı."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from confluent_kafka import Producer
from google.protobuf.timestamp_pb2 import Timestamp

from detector_svc.ports import FrameDetectionsBatch
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2

_CLASS_ID_TO_PROTO_LABEL: dict[int, int] = {
    0: spectrum_pb2.DETECTION_LABEL_SIGNAL,
    1: spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE,
    2: spectrum_pb2.DETECTION_LABEL_SWEEP,
    3: spectrum_pb2.DETECTION_LABEL_BURST,
}


def _to_proto_ts(dt: datetime) -> Timestamp:
    ts = Timestamp()
    utc_dt = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    ts.FromDatetime(utc_dt)
    return ts


def build_detections_envelope(
    batch: FrameDetectionsBatch,
    correlation_id: str,
    causation_id: str,
    event_id: str | None = None,
) -> envelope_pb2.EventEnvelope:
    """DetectionsPublished olayını ortak EventEnvelope içine sarar.

    [ÖĞREN] `correlation_id` tüm veri boru hattı boyunca aynen taşınır;
    `causation_id` ise bu tespiti tetikleyen `SpectrogramFrameReady` olayının kimliğidir.
    """
    proto_dets = [
        spectrum_pb2.SpectrumDetection(
            detection_id=d.detection_id,
            label=_CLASS_ID_TO_PROTO_LABEL.get(d.class_id, spectrum_pb2.DETECTION_LABEL_UNSPECIFIED),
            t_start=_to_proto_ts(d.t_start),
            t_end=_to_proto_ts(d.t_end),
            f_low_hz=d.f_low_hz,
            f_high_hz=d.f_high_hz,
            confidence=d.confidence,
            modulation=d.modulation,
            modulation_confidence=d.modulation_confidence,
        )
        for d in batch.detections
    ]
    payload_msg = spectrum_pb2.DetectionsPublished(
        frame_id=batch.frame_id,
        sensor_id=batch.sensor_id,
        session_id=batch.session_id,
        detector_model_version=batch.detector_model_version,
        detections=proto_dets,
    )
    return envelope_pb2.EventEnvelope(
        event_id=event_id or str(uuid.uuid4()),
        event_type="spectrum.detections.v1",
        schema_version=1,
        occurred_at=_to_proto_ts(datetime.now(timezone.utc)),
        producer="detector-svc",
        correlation_id=correlation_id,
        causation_id=causation_id,
        payload=payload_msg.SerializeToString(),
    )


class KafkaDetectionPublisher:
    def __init__(self, bootstrap_servers: str, topic: str) -> None:
        self._topic = topic
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "acks": "all",
                "enable.idempotence": True,
                "client.id": "kalkan-detector-svc",
            }
        )

    def publish_detections(
        self,
        batch: FrameDetectionsBatch,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        env = build_detections_envelope(
            batch=batch,
            correlation_id=correlation_id,
            causation_id=causation_id,
        )
        delivery_err: list[Exception] = []

        def on_delivery(err, _msg) -> None:
            if err is not None:
                delivery_err.append(RuntimeError(f"Kafka detection yayin hatasi: {err}"))

        # [NEDEN] Partition key = sensor_id -> aynı sensörün tespitleri zaman sırasıyla akar.
        self._producer.produce(
            topic=self._topic,
            key=batch.sensor_id.encode("utf-8"),
            value=env.SerializeToString(),
            on_delivery=on_delivery,
        )
        remaining = self._producer.flush(timeout=10.0)
        if remaining > 0:
            raise TimeoutError("Kafka detection yayini zaman asimina ugradi")
        if delivery_err:
            raise delivery_err[0]

    def close(self) -> None:
        self._producer.flush(timeout=5.0)
