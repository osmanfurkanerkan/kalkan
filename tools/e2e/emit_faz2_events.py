"""Faz 2 Canlı E2E & İdempotency Doğrulama Üreticisi.

[NEDEN] Kafka'ya gerçek Protobuf EventEnvelope olayları (SpectrogramFrameReady,
DetectionsPublished ve JammingDetected) yollar ve idempotency kanıtı için
DetectionsPublished + JammingDetected olaylarını AYNI event_id ile BİLEREK İKİ KEZ basar.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import uuid

from confluent_kafka import Producer
from google.protobuf.timestamp_pb2 import Timestamp

from kalkan.common.v1 import envelope_pb2
from kalkan.ew.v1 import jamming_pb2
from kalkan.spectrum.v1 import spectrum_pb2


def _ts(dt: datetime) -> Timestamp:
    t = Timestamp()
    t.FromDatetime(dt)
    return t


def _wrap(event_id: str, event_type: str, correlation_id: str, payload: bytes) -> bytes:
    env = envelope_pb2.EventEnvelope(
        event_id=event_id,
        event_type=event_type,
        schema_version=1,
        occurred_at=_ts(datetime.now(timezone.utc)),
        producer="faz2-e2e-emitter",
        correlation_id=correlation_id,
        payload=payload,
    )
    return env.SerializeToString()


def main() -> None:
    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")
    producer = Producer({"bootstrap.servers": bootstrap, "acks": "all"})

    now = datetime.now(timezone.utc)
    corr_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    frame_id = str(uuid.uuid4())
    det_signal_id = str(uuid.uuid4())
    det_jam_id = str(uuid.uuid4())
    anomaly_id = str(uuid.uuid4())

    # 1. SpectrogramFrameReady (spectrum.frames.v1)
    frame_msg = spectrum_pb2.SpectrogramFrameReady(
        frame_id=frame_id,
        sensor_id="S1",
        session_id=session_id,
        source_block_id=str(uuid.uuid4()),
        frame_start=_ts(now - timedelta(seconds=5)),
        duration_ms=262,
        f_start_hz=432_875_000.0,
        f_end_hz=433_125_000.0,
        fft_size=1024,
        hop_size=256,
        image_width_px=256,
        image_height_px=256,
        bucket="kalkan-spectrograms",
        object_key=f"frames/S1/{frame_id}.png",
    )
    producer.produce(
        "spectrum.frames.v1",
        key=b"S1",
        value=_wrap(str(uuid.uuid4()), "spectrum.frames.v1", corr_id, frame_msg.SerializeToString()),
    )

    # 2. DetectionsPublished (spectrum.detections.v1) — BİLEREK AYNI event_id İLE 2 KEZ!
    det_event_id = str(uuid.uuid4())
    det_msg = spectrum_pb2.DetectionsPublished(
        frame_id=frame_id,
        sensor_id="S1",
        session_id=session_id,
        detector_model_version="yolo11n-faz2-test",
        detections=[
            spectrum_pb2.SpectrumDetection(
                detection_id=det_signal_id,
                label=spectrum_pb2.DETECTION_LABEL_SIGNAL,
                t_start=_ts(now - timedelta(seconds=4)),
                t_end=_ts(now - timedelta(seconds=2)),
                f_low_hz=432_937_500.0,
                f_high_hz=432_962_500.0,
                confidence=0.93,
                modulation="QPSK",
                modulation_confidence=0.89,
            ),
            spectrum_pb2.SpectrumDetection(
                detection_id=det_jam_id,
                label=spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE,
                t_start=_ts(now - timedelta(seconds=3)),
                t_end=_ts(now - timedelta(seconds=1)),
                f_low_hz=432_990_000.0,
                f_high_hz=433_070_000.0,
                confidence=0.96,
            ),
        ],
    )
    det_bytes = _wrap(det_event_id, "spectrum.detections.v1", corr_id, det_msg.SerializeToString())
    producer.produce("spectrum.detections.v1", key=b"S1", value=det_bytes)
    producer.produce("spectrum.detections.v1", key=b"S1", value=det_bytes)  # DUPLICATE!

    # 3. JammingDetected (ew.jamming.detected.v1) — BİLEREK AYNI event_id İLE 2 KEZ!
    jam_event_id = str(uuid.uuid4())
    jam_msg = jamming_pb2.JammingDetected(
        anomaly_id=anomaly_id,
        sensor_id="S1",
        f_low_hz=432_990_000.0,
        f_high_hz=433_070_000.0,
        score=0.94,
        excess_power_db=18.2,
        first_seen=_ts(now - timedelta(seconds=3)),
        evidence_detection_ids=[det_jam_id],
        detector_model_version="yolo11n-faz2-test",
    )
    jam_bytes = _wrap(jam_event_id, "ew.jamming.detected.v1", corr_id, jam_msg.SerializeToString())
    producer.produce("ew.jamming.detected.v1", key=b"S1", value=jam_bytes)
    producer.produce("ew.jamming.detected.v1", key=b"S1", value=jam_bytes)  # DUPLICATE!

    producer.flush(timeout=10.0)
    print(
        json.dumps(
            {
                "sent_messages": 5,
                "unique_events": 3,
                "intentional_duplicates": 2,
                "correlation_id": corr_id,
                "det_event_id": det_event_id,
                "jam_event_id": jam_event_id,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
