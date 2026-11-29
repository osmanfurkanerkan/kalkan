"""3+ sensörü eşzamanlı gRPC client-streaming ile sensor-ingest'e gönderen istemci (FR-A01)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
import uuid

from google.protobuf.timestamp_pb2 import Timestamp
import grpc
import numpy as np

from kalkan.spectrum.v1 import ingest_pb2, ingest_pb2_grpc
from signal_sim.ground_truth import build_ground_truth_records, write_ground_truth_jsonl
from signal_sim.scenario import ScenarioConfig, SensorScenario
from signal_sim.waveforms import synthesize_chunk

MAX_GRPC_MESSAGE_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class SensorRunResult:
    sensor_id: str
    session_id: str
    blocks_stored: int
    total_samples: int
    elapsed_sec: float


def _stream_single_sensor(
    sensor: SensorScenario,
    session_id: str,
    duration_sec: float,
    chunk_samples: int,
    seed: int,
    base_start_ts: datetime,
    target: str,
    correlation_id: str,
    realtime: bool = False,
) -> SensorRunResult:
    rng = np.random.default_rng(seed)
    total_samples = int(round(duration_sec * sensor.sample_rate_hz))
    started = time.perf_counter()

    def request_iter():
        sent = 0
        seq = 0
        while sent < total_samples:
            n = min(chunk_samples, total_samples - sent)
            iq = synthesize_chunk(sensor=sensor, start_sample=sent, n_samples=n, rng=rng)
            # [DİKKAT] Little-endian complex64 byte düzeni (<c8) sözleşmedeki [I0, Q0, ...] formatıyla eşleşir.
            iq_bytes = np.ascontiguousarray(iq, dtype="<c8").tobytes()

            ts = Timestamp()
            chunk_ts = base_start_ts + timedelta(seconds=sent / sensor.sample_rate_hz)
            ts.FromDatetime(chunk_ts)

            yield ingest_pb2.StreamIqRequest(
                sensor_id=sensor.sensor_id,
                session_id=session_id,
                sequence_number=seq,
                captured_at=ts,
                center_freq_hz=sensor.center_freq_hz,
                sample_rate_hz=sensor.sample_rate_hz,
                iq_samples_cf32=iq_bytes,
                sample_count=n,
            )

            sent += n
            seq += 1
            if realtime:
                target_elapsed = sent / sensor.sample_rate_hz
                sleep_for = target_elapsed - (time.perf_counter() - started)
                if sleep_for > 0:
                    time.sleep(sleep_for)

    with grpc.insecure_channel(
        target,
        options=[
            ("grpc.max_send_message_length", MAX_GRPC_MESSAGE_BYTES),
            ("grpc.max_receive_message_length", MAX_GRPC_MESSAGE_BYTES),
        ],
    ) as channel:
        stub = ingest_pb2_grpc.SensorIngestServiceStub(channel)
        resp = stub.StreamIq(
            request_iter(),
            metadata=[("x-correlation-id", correlation_id)],
        )

    elapsed = time.perf_counter() - started
    return SensorRunResult(
        sensor_id=resp.sensor_id,
        session_id=resp.session_id,
        blocks_stored=resp.blocks_stored,
        total_samples=resp.total_samples,
        elapsed_sec=elapsed,
    )


def run_scenario(
    scenario: ScenarioConfig,
    target: str,
    gt_output: str | Path | None = None,
    realtime: bool = False,
) -> tuple[list[SensorRunResult], Path | None]:
    """Senaryodaki tüm sensörleri aynı anda ayrı iş parçacıklarında çalıştırır (FR-A01)."""
    base_start_ts = datetime.now(timezone.utc)
    correlation_id = str(uuid.uuid4())
    session_ids = {s.sensor_id: str(uuid.uuid4()) for s in scenario.sensors}

    gt_path: Path | None = None
    if gt_output is not None:
        records = build_ground_truth_records(
            scenario=scenario,
            session_ids=session_ids,
            base_start_ts=base_start_ts,
        )
        gt_path = write_ground_truth_jsonl(records, gt_output)

    with ThreadPoolExecutor(max_workers=len(scenario.sensors)) as pool:
        futures = [
            pool.submit(
                _stream_single_sensor,
                sensor=sensor,
                session_id=session_ids[sensor.sensor_id],
                duration_sec=scenario.duration_sec,
                chunk_samples=scenario.chunk_samples,
                seed=scenario.seed + idx,
                base_start_ts=base_start_ts,
                target=target,
                correlation_id=correlation_id,
                realtime=realtime,
            )
            for idx, sensor in enumerate(scenario.sensors)
        ]
        results = [f.result() for f in futures]

    return results, gt_path
