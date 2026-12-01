"""classifier-svc RF öznitelik, gRPC Classify, MinIO önbellek ve HTTP metrik testleri."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock
import urllib.error
import urllib.request

import grpc
import numpy as np
import pytest

from classifier_svc.config import Settings
from classifier_svc.features import MODULATION_CLASSES, NUM_FEATURES, decode_iq_cf32, extract_rf_features
from classifier_svc.grpc_server import build_grpc_server
from classifier_svc.main import JsonFormatter
from classifier_svc.metrics import ClassifierMetrics, start_observability_server
from classifier_svc.onnx_classifier import ClassificationResult, _probs_to_result
from classifier_svc.storage_minio import MinioModelLoader
from kalkan.spectrum.v1 import classifier_pb2, classifier_pb2_grpc


class FakeEngine:
    model_version = "modcls-test-v1"

    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    def classify_iq_bytes(self, iq_bytes: bytes) -> ClassificationResult:
        if self._fail:
            raise RuntimeError("ONNX runtime hatasi")
        iq = decode_iq_cf32(iq_bytes)
        feats = extract_rf_features(iq)
        # BPSK'da |C20| yuksek (~1.0), digerlerinde dusuk (~0.0)
        if feats[0] > 0.5:
            probs = np.array([0.96, 0.02, 0.01, 0.01], dtype=np.float32)
        else:
            probs = np.array([0.02, 0.91, 0.04, 0.03], dtype=np.float32)
        return _probs_to_result(probs, self.model_version)


def test_rf_features_distinguish_bpsk_qpsk_16qam_fm() -> None:
    rng = np.random.default_rng(7)
    n = 2048

    # Saf BPSK: |C20| ~= 1.0, |C40| ~= 2.0
    bpsk_syms = rng.choice(np.array([-1.0 + 0j, 1.0 + 0j]), size=256)
    bpsk = np.repeat(bpsk_syms, 8).astype(np.complex64)
    f_bpsk = extract_rf_features(bpsk)

    # Saf QPSK: |C20| ~= 0.0, |C40| ~= 1.0, amp_std ~= 0
    qpsk_syms = rng.choice(np.array([1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j]) / np.sqrt(2), size=256)
    qpsk = np.repeat(qpsk_syms, 8).astype(np.complex64)
    f_qpsk = extract_rf_features(qpsk)

    # 16QAM: degisken genlik (amp_std > 0.25)
    lv = np.array([-3.0, -1.0, 1.0, 3.0])
    grid = (lv[:, None] + 1j * lv[None, :]).ravel() / np.sqrt(10.0)
    qam16 = np.repeat(rng.choice(grid, size=256), 8).astype(np.complex64)
    f_qam = extract_rf_features(qam16)

    # FM: sabit zarf + surekli degisen faz (phase_zero_frac dusuk)
    t = np.arange(n, dtype=np.float64) / 250_000.0
    fm = np.exp(1j * 5.0 * np.sin(2.0 * np.pi * 2500.0 * t)).astype(np.complex64)
    f_fm = extract_rf_features(fm)

    assert f_bpsk.shape == (NUM_FEATURES,)
    assert f_bpsk[0] > 0.85  # BPSK |C20| ~= 1.0
    assert f_qpsk[0] < 0.25  # QPSK |C20| ~= 0.0
    assert f_qam[4] > 0.20  # 16QAM degisken genlikli -> yuksek amp_std
    assert f_fm[4] < f_qam[4]  # FM zarfi 16QAM'dan belirgin bicimde daha sabit
    assert f_fm[10] < f_bpsk[10]  # FM surekli faz degisimi -> PSK'dan dusuk phase_zero_frac


def test_decode_iq_cf32_validation() -> None:
    with pytest.raises(ValueError):
        decode_iq_cf32(b"123")
    arr = np.ones(16, dtype="<c8")
    decoded = decode_iq_cf32(arr.tobytes())
    assert len(decoded) == 16


def test_grpc_classify_roundtrip_and_errors() -> None:
    metrics = ClassifierMetrics()
    server, port = build_grpc_server(FakeEngine(), metrics, port=0)
    server.start()
    try:
        channel = grpc.insecure_channel(f"127.0.0.1:{port}")
        stub = classifier_pb2_grpc.ModulationClassifierServiceStub(channel)

        # Gecerli BPSK IQ istegi
        bpsk = np.repeat(np.array([-1.0 + 0j, 1.0 + 0j] * 64), 8).astype("<c8")
        resp = stub.Classify(
            classifier_pb2.ClassifyRequest(
                correlation_id="corr-1",
                sensor_id="S1",
                frame_id="f-1",
                detection_id="d-1",
                iq_cf32=bpsk.tobytes(),
                sample_rate_hz=250_000.0,
                bandwidth_hz=20_000.0,
            ),
            timeout=2.0,
        )
        assert resp.modulation == "BPSK"
        assert resp.confidence == pytest.approx(0.96, abs=1e-4)
        assert resp.model_version == "modcls-test-v1"
        assert set(resp.class_scores.keys()) == set(MODULATION_CLASSES)

        # Bos IQ -> INVALID_ARGUMENT
        with pytest.raises(grpc.RpcError) as exc_empty:
            stub.Classify(classifier_pb2.ClassifyRequest(sensor_id="S1", iq_cf32=b""))
        assert exc_empty.value.code() == grpc.StatusCode.INVALID_ARGUMENT

        # Kisa / bozuk IQ -> INVALID_ARGUMENT
        with pytest.raises(grpc.RpcError) as exc_bad:
            stub.Classify(classifier_pb2.ClassifyRequest(sensor_id="S1", iq_cf32=b"short"))
        assert exc_bad.value.code() == grpc.StatusCode.INVALID_ARGUMENT
        channel.close()
    finally:
        server.stop(grace=1.0)


def test_grpc_internal_error_path() -> None:
    metrics = ClassifierMetrics()
    server, port = build_grpc_server(FakeEngine(fail=True), metrics, port=0)
    server.start()
    try:
        channel = grpc.insecure_channel(f"127.0.0.1:{port}")
        stub = classifier_pb2_grpc.ModulationClassifierServiceStub(channel)
        iq = np.ones(64, dtype="<c8").tobytes()
        with pytest.raises(grpc.RpcError) as exc:
            stub.Classify(classifier_pb2.ClassifyRequest(iq_cf32=iq))
        assert exc.value.code() == grpc.StatusCode.INTERNAL
        channel.close()
    finally:
        server.stop(grace=1.0)


def test_config_formatter_minio_cache_and_http_obs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CLASSIFIER_GRPC_PORT", "50099")
    monkeypatch.setenv("CLASSIFIER_MODEL_VERSION", "modcls-v2")
    cfg = Settings.from_env()
    assert cfg.grpc_port == 50099
    assert cfg.model_version == "modcls-v2"

    rec = logging.LogRecord("classifier_svc", logging.INFO, __file__, 1, "hazir", (), None)
    parsed = json.loads(JsonFormatter().format(rec))
    assert parsed["service"] == "classifier-svc"

    loader = MinioModelLoader("http://localhost:9000", "u", "p")
    mock_body = MagicMock()
    mock_body.read.return_value = b"ONNX-BYTES"
    loader._client = MagicMock()
    loader._client.get_object.return_value = {"Body": mock_body}

    target = tmp_path / "modcls.onnx"
    assert loader.ensure_model_downloaded("kalkan-models", "classifier/v1/model.onnx", target) == target
    assert loader.ensure_model_downloaded("kalkan-models", "classifier/v1/model.onnx", target) == target
    assert loader._client.get_object.call_count == 1

    metrics = ClassifierMetrics()
    ready = {"ok": False}
    srv = start_observability_server(0, metrics, lambda: ready["ok"])
    port = srv.server_address[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
            assert r.status == 200
        with pytest.raises(urllib.error.HTTPError) as e503:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/ready")
        assert e503.value.code == 503
        ready["ok"] = True
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready") as r:
            assert r.status == 200
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics") as r:
            assert "kalkan_classifier_inference_seconds" in r.read().decode("utf-8")
        with pytest.raises(urllib.error.HTTPError) as e404:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/nope")
        assert e404.value.code == 404
    finally:
        srv.shutdown()
