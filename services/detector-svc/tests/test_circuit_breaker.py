"""Devre Kesici (Circuit Breaker) ve NFR-09 kademeli bozulma (graceful degradation) testleri."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from google.protobuf.timestamp_pb2 import Timestamp
import numpy as np
import pytest

from detector_svc.classifier_client import (
    CircuitBreaker,
    GrpcClassifierClient,
    extract_baseband_iq_snippet,
)
from detector_svc.metrics import DetectorMetrics
from detector_svc.ports import FrameDetectionsBatch, ModulationPrediction, RawBoxDetection
from detector_svc.service import DetectorService
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2


class _FakeClock:
    def __init__(self, t: float = 0.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


class _FakeStub:
    def __init__(self, fail: bool = False, modulation: str = "QPSK") -> None:
        self.fail = fail
        self.modulation = modulation
        self.calls = 0

    def Classify(self, req, timeout: float = 0.15):  # noqa: N802
        self.calls += 1
        assert timeout > 0
        if self.fail:
            raise RuntimeError("gRPC DEADLINE_EXCEEDED")
        return SimpleNamespace(modulation=self.modulation, confidence=0.94, model_version="modcls-v1")


class _FakeStore:
    def __init__(self, data: dict[tuple[str, str], bytes]) -> None:
        self._data = data

    def get_bytes(self, bucket: str, key: str) -> bytes:
        return self._data[(bucket, key)]


class _FakeEngine:
    def __init__(self, boxes: list[RawBoxDetection]) -> None:
        self._boxes = boxes

    def detect_png(self, _png_bytes: bytes) -> list[RawBoxDetection]:
        return self._boxes


class _FakePublisher:
    def __init__(self) -> None:
        self.batches: list[FrameDetectionsBatch] = []

    def publish_detections(
        self,
        batch: FrameDetectionsBatch,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        self.batches.append(batch)


def _make_frame_envelope() -> bytes:
    ts = Timestamp()
    ts.FromDatetime(datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc))
    frame = spectrum_pb2.SpectrogramFrameReady(
        frame_id="f-100",
        sensor_id="S1",
        session_id="sess-1",
        source_block_id="blk-1",
        frame_start=ts,
        duration_ms=262,
        f_start_hz=432_875_000.0,
        f_end_hz=433_125_000.0,
        fft_size=1024,
        hop_size=256,
        image_width_px=512,
        image_height_px=256,
        bucket="kalkan-spectrograms",
        object_key="S1/f-100.png",
    )
    return envelope_pb2.EventEnvelope(
        event_id="evt-100",
        event_type="spectrum.frames.v1",
        schema_version=1,
        producer="dsp-svc",
        correlation_id="corr-100",
        payload=frame.SerializeToString(),
    ).SerializeToString()


def test_circuit_breaker_state_transitions_and_fail_fast() -> None:
    clock = _FakeClock(0.0)
    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_sec=10.0, clock=clock)
    stub = _FakeStub(fail=True)
    client = GrpcClassifierClient(target="unused:50052", timeout_sec=0.1, breaker=breaker, stub=stub)

    iq = np.ones(128, dtype="<c8").tobytes()
    assert client.breaker_state == "closed"

    # 1. ve 2. hatalar -> devre acilir (OPEN)
    p1, o1 = client.classify(iq, 250_000.0, 20_000.0, "c", "S1", "f", "d1")
    p2, o2 = client.classify(iq, 250_000.0, 20_000.0, "c", "S1", "f", "d2")
    assert (p1, o1) == (None, "error")
    assert (p2, o2) == (None, "error")
    assert client.breaker_state == "open"
    assert stub.calls == 2

    # 3. cagri devre acikken ag cagrisi HIC yapmaz (fail-fast)
    p3, o3 = client.classify(iq, 250_000.0, 20_000.0, "c", "S1", "f", "d3")
    assert (p3, o3) == (None, "circuit_open")
    assert stub.calls == 2

    # 10 sn gecince HALF_OPEN -> basarili deneme devreyi CLOSED yapar
    clock.t = 11.0
    assert client.breaker_state == "half_open"
    stub.fail = False
    p4, o4 = client.classify(iq, 250_000.0, 20_000.0, "c", "S1", "f", "d4")
    assert o4 == "ok"
    assert p4 == ModulationPrediction(modulation="QPSK", confidence=0.94, model_version="modcls-v1")
    assert client.breaker_state == "closed"
    assert stub.calls == 3


def test_detector_service_enriches_signal_and_survives_classifier_outage_nfr09() -> None:
    iq_bytes = (np.ones(4096, dtype="<c8") * (1.0 + 0.5j)).tobytes()
    store = _FakeStore(
        {
            ("kalkan-spectrograms", "S1/f-100.png"): b"png",
            ("kalkan-iq", "sensors/S1/sess-1/blk-1.cf32"): iq_bytes,
        }
    )
    engine = _FakeEngine(
        [
            RawBoxDetection(class_id=0, confidence=0.95, x1=0.2, y1=0.0, x2=0.4, y2=1.0),  # signal
            RawBoxDetection(class_id=1, confidence=0.90, x1=0.6, y1=0.0, x2=0.9, y2=1.0),  # wideband_noise
        ]
    )

    # 1. classifier-svc saglikliyken yalnizca SIGNAL tespiti zenginlesir
    pub_ok = _FakePublisher()
    metrics_ok = DetectorMetrics()
    stub_ok = _FakeStub(fail=False, modulation="16QAM")
    client_ok = GrpcClassifierClient("unused", stub=stub_ok)
    svc_ok = DetectorService(store, engine, pub_ok, "yolo11n-v1", metrics=metrics_ok, classifier=client_ok)

    batch_ok = svc_ok.process_frame_envelope(_make_frame_envelope())
    assert len(batch_ok.detections) == 2
    assert batch_ok.detections[0].modulation == "16QAM"
    assert batch_ok.detections[0].modulation_confidence == pytest.approx(0.94)
    assert batch_ok.detections[1].modulation == ""  # jammer siniflandirilmaz
    assert stub_ok.calls == 1

    # 2. NFR-09: classifier-svc coktugunde detector-svc YINE de tespitleri kesintisiz yayinlar
    pub_down = _FakePublisher()
    metrics_down = DetectorMetrics()
    client_down = GrpcClassifierClient("unused", stub=_FakeStub(fail=True))
    svc_down = DetectorService(store, engine, pub_down, "yolo11n-v1", metrics=metrics_down, classifier=client_down)

    batch_down = svc_down.process_frame_envelope(_make_frame_envelope())
    assert len(pub_down.batches) == 1
    assert len(batch_down.detections) == 2
    assert batch_down.detections[0].modulation == ""
    assert metrics_down.classifier_calls_total.labels(outcome="error")._value.get() == 1.0


def test_extract_baseband_iq_snippet_handles_valid_and_short_inputs() -> None:
    iq = np.ones(4096, dtype="<c8").tobytes()
    out = extract_baseband_iq_snippet(
        raw_iq_bytes=iq,
        sample_rate_hz=250_000.0,
        f_start_hz=432_875_000.0,
        f_end_hz=433_125_000.0,
        f_low_hz=432_950_000.0,
        f_high_hz=432_980_000.0,
        y1=0.0,
        y2=1.0,
        max_samples=1024,
    )
    assert len(out) == 1024 * 8
    assert extract_baseband_iq_snippet(b"tiny", 250_000.0, 0, 100, 10, 20, 0, 1) == b""
