"""ADR-003 Benchmark: Protobuf vs. JSON Serileştirme Boyutu ve Hızı.

[NEDEN] "Protobuf daha hızlı ve küçük" demek yerine aynı `EventEnvelope + IqBlockStored`
olayını 10.000 kez iki formatta kodlayıp/çözerek gerçek sayıları ölçüyoruz.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import time
import uuid

from google.protobuf.timestamp_pb2 import Timestamp

from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import ingest_pb2

ITERATIONS = 10_000


def main() -> None:
    now = datetime.now(timezone.utc)
    ts = Timestamp()
    ts.FromDatetime(now)

    event_id = str(uuid.uuid4())
    corr_id = str(uuid.uuid4())
    block_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    obj_key = f"sensors/S1/{session_id}/{block_id}.cf32"

    # --- 1. Protobuf ---
    proto_payload = ingest_pb2.IqBlockStored(
        sensor_id="S1",
        session_id=session_id,
        block_id=block_id,
        start_ts=ts,
        duration_ms=262,
        center_freq_hz=433_000_000.0,
        sample_rate_hz=250_000.0,
        sample_count=65536,
        bucket="kalkan-iq",
        object_key=obj_key,
        byte_size=524288,
    )
    proto_env = envelope_pb2.EventEnvelope(
        event_id=event_id,
        event_type="spectrum.iq.blocks.v1",
        schema_version=1,
        occurred_at=ts,
        producer="sensor-ingest",
        correlation_id=corr_id,
        causation_id="",
        payload=proto_payload.SerializeToString(),
    )

    t0 = time.perf_counter()
    proto_bytes = b""
    for _ in range(ITERATIONS):
        proto_bytes = proto_env.SerializeToString()
    proto_ser_us = ((time.perf_counter() - t0) / ITERATIONS) * 1e6

    t0 = time.perf_counter()
    for _ in range(ITERATIONS):
        e = envelope_pb2.EventEnvelope()
        e.ParseFromString(proto_bytes)
        p = ingest_pb2.IqBlockStored()
        p.ParseFromString(e.payload)
    proto_deser_us = ((time.perf_counter() - t0) / ITERATIONS) * 1e6

    # --- 2. JSON eşdeğeri ---
    json_obj = {
        "event_id": event_id,
        "event_type": "spectrum.iq.blocks.v1",
        "schema_version": 1,
        "occurred_at": now.isoformat(),
        "producer": "sensor-ingest",
        "correlation_id": corr_id,
        "causation_id": "",
        "payload": {
            "sensor_id": "S1",
            "session_id": session_id,
            "block_id": block_id,
            "start_ts": now.isoformat(),
            "duration_ms": 262,
            "center_freq_hz": 433_000_000.0,
            "sample_rate_hz": 250_000.0,
            "sample_count": 65536,
            "bucket": "kalkan-iq",
            "object_key": obj_key,
            "byte_size": 524288,
        },
    }

    t0 = time.perf_counter()
    json_bytes = b""
    for _ in range(ITERATIONS):
        json_bytes = json.dumps(json_obj).encode("utf-8")
    json_ser_us = ((time.perf_counter() - t0) / ITERATIONS) * 1e6

    t0 = time.perf_counter()
    for _ in range(ITERATIONS):
        _ = json.loads(json_bytes.decode("utf-8"))
    json_deser_us = ((time.perf_counter() - t0) / ITERATIONS) * 1e6

    result = {
        "iterations": ITERATIONS,
        "protobuf": {
            "size_bytes": len(proto_bytes),
            "serialize_us": round(proto_ser_us, 2),
            "deserialize_us": round(proto_deser_us, 2),
        },
        "json": {
            "size_bytes": len(json_bytes),
            "serialize_us": round(json_ser_us, 2),
            "deserialize_us": round(json_deser_us, 2),
        },
        "size_reduction_pct": round((1 - len(proto_bytes) / len(json_bytes)) * 100.0, 1),
        "serialize_speedup_x": round(json_ser_us / max(proto_ser_us, 1e-6), 2),
        "deserialize_speedup_x": round(json_deser_us / max(proto_deser_us, 1e-6), 2),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
