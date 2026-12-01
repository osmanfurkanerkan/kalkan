"""DetectorService iş mantığı, Protobuf zarf bütünlüğü, hata metrikleri ve HTTP uçları testleri."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from unittest.mock import MagicMock
import urllib.error
import urllib.request

from google.protobuf.timestamp_pb2 import Timestamp
import pytest

from detector_svc.config import Settings
from detector_svc.kafka_io import build_detections_envelope
from detector_svc.main import JsonFormatter
from detector_svc.metrics import DetectorMetrics, start_observability_server
from detector_svc.ports import FrameDetectionsBatch, RawBoxDetection
from detector_svc.service import DetectorService
from detector_svc.storage_minio import MinioObjectStore
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2


class FakeStore:
    def __init__(self, data: dict[tuple[str, str], bytes], fail: bool = False) -> None:
        self._data = data
        self._fail = fail

    def get_bytes(self, bucket: str, key: str) -> bytes:
        if self._fail:
            raise RuntimeError("MinIO baglanti hatasi")
        return self._data[(bucket, key)]


class FakeEngine:
    def __init__(self, boxes: list[RawBoxDetection], fail: bool = False) -> None:
        self._boxes = boxes
        self._fail = fail

    def detect_png(self, png_bytes: bytes) -> list[RawBoxDetection]:
        if self._fail:
            raise RuntimeError("ONNX cikarim hatasi")
        assert len(png_bytes) > 0
        return self._boxes


class FakePublisher:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail
        self.published: list[tuple[FrameDetectionsBatch, str, str]] = []

    def publish_detections(
        self,
        batch: FrameDetectionsBatch,
        correlation_id: str,
        causation_id: str,
    ) -> None:
        if self._fail:
            raise RuntimeError("Kafka broker ulasilamiyor")
        self.published.append((batch, correlation_id, causation_id))


def _make_frame_envelope(
    event_type: str = "spectrum.frames.v1",
    frame_id: str = "frame-001",
    sensor_id: str = "S1",
    object_key: str = "S1/2026/frame-001.png",
) -> bytes:
    ts = Timestamp()
    ts.FromDatetime(datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc))
    frame = spectrum_pb2.SpectrogramFrameReady(
        frame_id=frame_id,
        sensor_id=sensor_id,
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
        object_key=object_key,
    )
    env = envelope_pb2.EventEnvelope(
        event_id="evt-frame-123",
        event_type=event_type,
        schema_version=1,
        producer="dsp-svc",
        correlation_id="corr-xyz",
        causation_id="evt-iq-001",
        payload=frame.SerializeToString(),
    )
    return env.SerializeToString()


def test_detector_service_end_to_end_and_protobuf_roundtrip() -> None:
    store = FakeStore({("kalkan-spectrograms", "S1/2026/frame-001.png"): b"fake-png-bytes"})
    engine = FakeEngine(
        [
            RawBoxDetection(class_id=0, confidence=0.95, x1=0.1, y1=0.0, x2=0.3, y2=1.0),
            RawBoxDetection(class_id=1, confidence=0.88, x1=0.5, y1=0.2, x2=0.9, y2=0.8),
        ]
    )
    publisher = FakePublisher()
    metrics = DetectorMetrics()

    svc = DetectorService(
        store=store,
        engine=engine,
        publisher=publisher,
        model_version="yolo11n-v1",
        metrics=metrics,
    )
    batch = svc.process_frame_envelope(_make_frame_envelope())

    assert batch.frame_id == "frame-001"
    assert batch.sensor_id == "S1"
    assert batch.detector_model_version == "yolo11n-v1"
    assert len(batch.detections) == 2

    # Causation ve correlation zinciri dogrulanir
    assert len(publisher.published) == 1
    pub_batch, corr_id, caus_id = publisher.published[0]
    assert corr_id == "corr-xyz"
    assert caus_id == "evt-frame-123"

    # Protobuf EventEnvelope + DetectionsPublished round-trip
    raw_env = build_detections_envelope(pub_batch, corr_id, caus_id, event_id="evt-det-1").SerializeToString()
    parsed_env = envelope_pb2.EventEnvelope()
    parsed_env.ParseFromString(raw_env)
    assert parsed_env.event_type == "spectrum.detections.v1"
    assert parsed_env.producer == "detector-svc"
    assert parsed_env.correlation_id == "corr-xyz"
    assert parsed_env.causation_id == "evt-frame-123"

    parsed_payload = spectrum_pb2.DetectionsPublished()
    parsed_payload.ParseFromString(parsed_env.payload)
    assert parsed_payload.detector_model_version == "yolo11n-v1"
    assert len(parsed_payload.detections) == 2
    assert parsed_payload.detections[0].label == spectrum_pb2.DETECTION_LABEL_SIGNAL
    assert parsed_payload.detections[1].label == spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE
    assert parsed_payload.detections[0].f_low_hz == pytest.approx(432_900_000.0)


def test_detector_service_publishes_empty_batch_for_clean_frame() -> None:
    store = FakeStore({("kalkan-spectrograms", "S1/2026/frame-001.png"): b"clean-png"})
    engine = FakeEngine([])
    publisher = FakePublisher()
    svc = DetectorService(store, engine, publisher, model_version="yolo11n-v1")

    batch = svc.process_frame_envelope(_make_frame_envelope())
    assert batch.detections == []
    assert len(publisher.published) == 1


def test_detector_service_error_stages_increment_metrics() -> None:
    # 1. Yanlis event_type -> decode error
    m1 = DetectorMetrics()
    svc1 = DetectorService(FakeStore({}), FakeEngine([]), FakePublisher(), "v1", m1)
    with pytest.raises(ValueError):
        svc1.process_frame_envelope(_make_frame_envelope(event_type="wrong.topic.v1"))
    assert m1.errors_total.labels(stage="decode")._value.get() == 1.0

    # 2. MinIO okuma hatasi
    m2 = DetectorMetrics()
    svc2 = DetectorService(FakeStore({}, fail=True), FakeEngine([]), FakePublisher(), "v1", m2)
    with pytest.raises(RuntimeError):
        svc2.process_frame_envelope(_make_frame_envelope())
    assert m2.errors_total.labels(stage="minio_read")._value.get() == 1.0

    # 3. ONNX cikarim hatasi
    m3 = DetectorMetrics()
    store = FakeStore({("kalkan-spectrograms", "S1/2026/frame-001.png"): b"png"})
    svc3 = DetectorService(store, FakeEngine([], fail=True), FakePublisher(), "v1", m3)
    with pytest.raises(RuntimeError):
        svc3.process_frame_envelope(_make_frame_envelope())
    assert m3.errors_total.labels(stage="inference")._value.get() == 1.0

    # 4. Kafka yayin hatasi
    m4 = DetectorMetrics()
    svc4 = DetectorService(store, FakeEngine([]), FakePublisher(fail=True), "v1", m4)
    with pytest.raises(RuntimeError):
        svc4.process_frame_envelope(_make_frame_envelope())
    assert m4.errors_total.labels(stage="kafka_publish")._value.get() == 1.0


def test_settings_from_env_and_json_formatter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DETECTOR_HTTP_PORT", "8099")
    monkeypatch.setenv("DETECTOR_MODEL_VERSION", "yolo11n-v2")
    monkeypatch.setenv("DETECTOR_CONF_THRESH", "0.35")

    cfg = Settings.from_env()
    assert cfg.http_port == 8099
    assert cfg.model_version == "yolo11n-v2"
    assert cfg.conf_thresh == pytest.approx(0.35)

    formatter = JsonFormatter()
    rec = logging.LogRecord("detector_svc", logging.INFO, __file__, 1, "merhaba", (), None)
    rec.sensor_id = "S2"
    parsed = json.loads(formatter.format(rec))
    assert parsed["service"] == "detector-svc"
    assert parsed["sensor_id"] == "S2"


def test_minio_model_cache_download_and_reuse(tmp_path: Path) -> None:
    store = MinioObjectStore("http://localhost:9000", "u", "p")
    mock_body = MagicMock()
    mock_body.read.return_value = b"ONNX-BINARY-BYTES"
    store._client = MagicMock()
    store._client.get_object.return_value = {"Body": mock_body}

    target = tmp_path / "models" / "best.onnx"
    # Ilk cagirda MinIO'dan indirir
    p1 = store.ensure_model_downloaded("kalkan-models", "detector/v1/best.onnx", target)
    assert p1 == target
    assert target.read_bytes() == b"ONNX-BINARY-BYTES"
    assert store._client.get_object.call_count == 1

    # Ikinci cagirda yerelden okur, MinIO'ya tekrar gitmez
    p2 = store.ensure_model_downloaded("kalkan-models", "detector/v1/best.onnx", target)
    assert p2 == target
    assert store._client.get_object.call_count == 1


def test_observability_http_endpoints() -> None:
    metrics = DetectorMetrics()
    ready_flag = {"ready": False}
    server = start_observability_server(0, metrics, lambda: ready_flag["ready"])
    port = server.server_address[1]
    try:
        # /health -> 200
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as resp:
            assert resp.status == 200

        # /ready -> 503 (henuz hazir degil)
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/ready")
        assert exc.value.code == 503

        # /ready -> 200 (hazir)
        ready_flag["ready"] = True
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready") as resp:
            assert resp.status == 200

        # /metrics -> Prometheus metni
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics") as resp:
            body = resp.read().decode("utf-8")
            assert "kalkan_detector_inference_seconds" in body

        # /unknown -> 404
        with pytest.raises(urllib.error.HTTPError) as exc404:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/unknown")
        assert exc404.value.code == 404
    finally:
        server.shutdown()
