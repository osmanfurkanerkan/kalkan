"""Senaryo YAML yükleme, ground truth JSONL ve 3 sensörlü eşzamanlı gRPC akış testleri."""

from __future__ import annotations

from concurrent import futures
import json
from pathlib import Path
import threading

import grpc
import pytest

from kalkan.spectrum.v1 import ingest_pb2, ingest_pb2_grpc
from signal_sim.grpc_client import run_scenario
from signal_sim.scenario import ScenarioConfig, SensorScenario, SignalSpec, load_scenario


def test_faz1_demo_yaml_meets_fr_a01_and_fr_a03() -> None:
    """FR-A01 (>= 3 sensör) ve FR-A03 (6 sinyal türü) demo YAML dosyasında sağlanmalı."""
    yaml_path = Path("/app/scenarios/faz1_demo.yaml")
    if not yaml_path.exists():
        yaml_path = Path(__file__).resolve().parents[3] / "scenarios" / "faz1_demo.yaml"

    cfg = load_scenario(yaml_path)
    assert len(cfg.sensors) >= 3
    all_kinds = {sig.kind for s in cfg.sensors for sig in s.signals}
    assert {"bpsk", "qpsk", "16qam", "fm", "wideband_noise", "sweep"}.issubset(all_kinds)


def test_invalid_signal_kind_and_nyquist_rejected() -> None:
    bad_kind = SignalSpec("unknown_mod", "signal", None, 0.0, 1.0, 0.0, 1000.0, 10.0)
    with pytest.raises(ValueError, match="Desteklenmeyen"):
        bad_kind.validate(duration_sec=2.0, sample_rate_hz=100_000.0)

    bad_nyquist = SignalSpec("bpsk", "signal", "BPSK", 0.0, 1.0, 60_000.0, 1000.0, 10.0)
    with pytest.raises(ValueError, match="Nyquist"):
        bad_nyquist.validate(duration_sec=2.0, sample_rate_hz=100_000.0)


class _RecordingIngestServicer(ingest_pb2_grpc.SensorIngestServiceServicer):
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.received_sensors: dict[str, int] = {}
        self.correlation_ids: set[str] = set()

    def StreamIq(self, request_iterator, context):  # noqa: N802
        meta = dict(context.invocation_metadata() or [])
        sensor_id = ""
        session_id = ""
        total_samples = 0
        chunks = 0
        for req in request_iterator:
            sensor_id = req.sensor_id
            session_id = req.session_id
            total_samples += req.sample_count
            chunks += 1
        with self._lock:
            self.received_sensors[sensor_id] = total_samples
            if "x-correlation-id" in meta:
                self.correlation_ids.add(meta["x-correlation-id"])
        return ingest_pb2.StreamIqResponse(
            sensor_id=sensor_id,
            session_id=session_id,
            blocks_stored=chunks,
            total_samples=total_samples,
        )


def test_three_sensors_stream_concurrently_and_write_ground_truth(tmp_path: Path) -> None:
    """FR-A01 + FR-A02: 3 sensör eşzamanlı gRPC stream yollar ve ground truth JSONL yazar."""
    servicer = _RecordingIngestServicer()
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=6))
    ingest_pb2_grpc.add_SensorIngestServiceServicer_to_server(servicer, server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()

    try:
        sensors = tuple(
            SensorScenario(
                sensor_id=f"S{i}",
                center_freq_hz=433e6 + i * 500_000.0,
                sample_rate_hz=20_000.0,
                noise_floor_power=1e-3,
                signals=(
                    SignalSpec(
                        kind="qpsk" if i == 1 else ("wideband_noise" if i == 2 else "sweep"),
                        label="signal" if i == 1 else ("wideband_noise" if i == 2 else "sweep"),
                        modulation="QPSK" if i == 1 else None,
                        start_sec=0.1,
                        end_sec=0.4,
                        freq_offset_hz=2_000.0,
                        bandwidth_hz=4_000.0,
                        snr_db=12.0,
                    ),
                ),
            )
            for i in (1, 2, 3)
        )
        scenario = ScenarioConfig(
            name="test_three_sensors",
            seed=42,
            duration_sec=0.5,
            chunk_samples=4_000,
            sensors=sensors,
        )
        gt_file = tmp_path / "ground_truth.jsonl"
        results, written = run_scenario(scenario=scenario, target=f"127.0.0.1:{port}", gt_output=gt_file)

        assert len(results) == 3
        assert set(servicer.received_sensors.keys()) == {"S1", "S2", "S3"}
        assert all(samples == 10_000 for samples in servicer.received_sensors.values())
        assert len(servicer.correlation_ids) == 1  # Aynı senaryo koşusu tek correlation_id taşır

        assert written == gt_file and gt_file.exists()
        lines = [json.loads(line) for line in gt_file.read_text(encoding="utf-8").splitlines()]
        assert len(lines) == 3
        for rec in lines:
            assert rec["f_low_hz"] < rec["f_high_hz"]
            assert rec["t_start_utc"] < rec["t_end_utc"]
    finally:
        server.stop(grace=1)
