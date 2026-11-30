"""DspService (Claim-Check, correlation/causation zinciri) ve gözlemlenebilirlik testleri."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import urllib.error
import urllib.request
import uuid

from google.protobuf.timestamp_pb2 import Timestamp
import numpy as np
import pytest

from dsp_svc.config import Settings, StftConfig
from dsp_svc.kafka_io import build_frame_ready_envelope
from dsp_svc.main import JsonFormatter
from dsp_svc.metrics import DspMetrics, start_observability_server
from dsp_svc.ports import SpectrogramFrameMeta
from dsp_svc.service import DspService
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import ingest_pb2, spectrum_pb2


class FakeObjectStore:
    def __init__(self, fail_put: bool = False) -> None:
        self.fail_put = fail_put
        self.objects: dict[tuple[str, str], bytes] = {}
        self.order: list[str] = []

    def get_bytes(self, bucket: str, key: str) -> bytes:
        self.order.append("minio_get")
        return self.objects[(bucket, key)]

    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "image/png",
    ) -> None:
        self.order.append("minio_put")
        if self.fail_put:
            raise RuntimeError("MinIO yazma hatasi")
        self.objects[(bucket, key)] = data


class FakeFramePublisher:
    def __init__(self, shared_order: list[str]) -> None:
        self.order = shared_order
        self.published: list[tuple[SpectrogramFrameMeta, str, str]] = []

    def publish_frame_ready(
        self,
        meta: SpectrogramFrameMeta,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        self.order.append("kafka_publish")
        self.published.append((meta, correlation_id, causation_id))


def _make_iq_envelope(
    event_id: str,
    correlation_id: str,
    bucket: str,
    key: str,
    sample_count: int = 8192,
) -> bytes:
    ts = Timestamp()
    ts.FromDatetime(datetime(2026, 11, 30, 18, 0, 0, tzinfo=timezone.utc))
    payload = ingest_pb2.IqBlockStored(
        sensor_id="S1",
        session_id=str(uuid.uuid4()),
        block_id=str(uuid.uuid4()),
        start_ts=ts,
        duration_ms=33,
        center_freq_hz=433_000_000.0,
        sample_rate_hz=250_000.0,
        sample_count=sample_count,
        bucket=bucket,
        object_key=key,
        byte_size=sample_count * 8,
    )
    env = envelope_pb2.EventEnvelope(
        event_id=event_id,
        event_type="spectrum.iq.blocks.v1",
        schema_version=1,
        occurred_at=ts,
        producer="sensor-ingest",
        correlation_id=correlation_id,
        payload=payload.SerializeToString(),
    )
    return env.SerializeToString()


def test_dsp_service_processes_iq_block_and_preserves_causation_chain() -> None:
    store = FakeObjectStore()
    rng = np.random.default_rng(1)
    iq = (rng.normal(0, 0.02, 8192) + 1j * rng.normal(0, 0.02, 8192)).astype("<c8")
    store.objects[("kalkan-iq", "sensors/S1/sess/blk.cf32")] = iq.tobytes()

    pub = FakeFramePublisher(shared_order=store.order)
    metrics = DspMetrics()
    svc = DspService(
        store=store,
        publisher=pub,
        spectrogram_bucket="kalkan-spectrograms",
        stft_config=StftConfig(fft_size=512, hop_size=128, image_width=256, image_height=128),
        metrics=metrics,
    )

    src_event_id = str(uuid.uuid4())
    corr_id = str(uuid.uuid4())
    raw = _make_iq_envelope(src_event_id, corr_id, "kalkan-iq", "sensors/S1/sess/blk.cf32")

    meta = svc.process_iq_block_envelope(raw)

    assert store.order == ["minio_get", "minio_put", "kafka_publish"]
    assert ("kalkan-spectrograms", meta.object_key) in store.objects
    assert store.objects[("kalkan-spectrograms", meta.object_key)][:8] == b"\x89PNG\r\n\x1a\n"
    assert meta.f_start_hz == pytest.approx(432_875_000.0)
    assert meta.f_end_hz == pytest.approx(433_125_000.0)

    # Correlation ve causation zinciri korunmalı!
    assert len(pub.published) == 1
    _, out_corr, out_causation = pub.published[0]
    assert out_corr == corr_id
    assert out_causation == src_event_id

    # Protobuf round-trip kontrolü
    out_env = build_frame_ready_envelope(meta, out_corr, out_causation)
    decoded_payload = spectrum_pb2.SpectrogramFrameReady()
    decoded_payload.ParseFromString(out_env.payload)
    assert decoded_payload.sensor_id == "S1"
    assert decoded_payload.fft_size == 512


def test_minio_put_failure_never_publishes_frame_event() -> None:
    store = FakeObjectStore(fail_put=True)
    iq = np.zeros(8192, dtype="<c8")
    store.objects[("kalkan-iq", "sensors/S1/sess/blk.cf32")] = iq.tobytes()
    pub = FakeFramePublisher(shared_order=store.order)
    metrics = DspMetrics()
    svc = DspService(
        store=store,
        publisher=pub,
        spectrogram_bucket="kalkan-spectrograms",
        stft_config=StftConfig(fft_size=512, hop_size=128),
        metrics=metrics,
    )

    raw = _make_iq_envelope(str(uuid.uuid4()), str(uuid.uuid4()), "kalkan-iq", "sensors/S1/sess/blk.cf32")
    with pytest.raises(RuntimeError, match="MinIO yazma hatasi"):
        svc.process_iq_block_envelope(raw)

    assert len(pub.published) == 0
    assert metrics.errors_total.labels(stage="minio_put")._value.get() == 1.0


def test_settings_metrics_and_json_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DSP_FFT_SIZE", "512")
    monkeypatch.setenv("DSP_HOP_SIZE", "128")
    monkeypatch.setenv("DSP_WINDOW", "hamming")
    cfg = Settings.from_env()
    assert cfg.stft.fft_size == 512
    assert cfg.stft.window == "hamming"

    formatter = JsonFormatter()
    rec = logging.LogRecord("dsp_svc", logging.INFO, __file__, 1, "hazir", (), None)
    rec.sensor_id = "S1"
    parsed = json.loads(formatter.format(rec))
    assert parsed["service"] == "dsp-svc"
    assert parsed["sensor_id"] == "S1"

    metrics = DspMetrics()
    ready = {"ok": False}
    srv = start_observability_server(0, metrics, lambda: ready["ok"])
    port = srv.server_address[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
            assert r.status == 200
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/ready")
        assert exc.value.code == 503
        ready["ok"] = True
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready") as r:
            assert r.status == 200
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics") as r:
            assert "kalkan_dsp_frames_produced_total" in r.read().decode("utf-8")
    finally:
        srv.shutdown()
