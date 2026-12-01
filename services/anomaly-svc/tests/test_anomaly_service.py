"""anomaly-svc histerezis durum makinesi, Protobuf zarfları ve NFR-05 Altın Senaryo (FP/FN) testleri."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
import urllib.error
import urllib.request

from google.protobuf.timestamp_pb2 import Timestamp
import pytest

from anomaly_svc.config import AnomalyRulesConfig, Settings
from anomaly_svc.kafka_io import build_jamming_cleared_envelope, build_jamming_detected_envelope
from anomaly_svc.main import JsonFormatter
from anomaly_svc.metrics import AnomalyMetrics, start_observability_server
from anomaly_svc.ports import JammingClearedEvent, JammingDetectedEvent
from anomaly_svc.service import AnomalyService, compute_band_bucket
from anomaly_svc.state_store import InMemoryAnomalyStore
from kalkan.common.v1 import envelope_pb2
from kalkan.ew.v1 import jamming_pb2
from kalkan.spectrum.v1 import spectrum_pb2


class FakePublisher:
    def __init__(self) -> None:
        self.detected: list[tuple[JammingDetectedEvent, str, str]] = []
        self.cleared: list[tuple[JammingClearedEvent, str, str]] = []

    def publish_detected(self, event: JammingDetectedEvent, correlation_id: str, causation_id: str) -> None:
        self.detected.append((event, correlation_id, causation_id))

    def publish_cleared(self, event: JammingClearedEvent, correlation_id: str, causation_id: str) -> None:
        self.cleared.append((event, correlation_id, causation_id))


def _ts(dt: datetime) -> Timestamp:
    t = Timestamp()
    t.FromDatetime(dt)
    return t


def _make_detections_envelope(
    sensor_id: str,
    frame_id: str,
    occurred_at: datetime,
    detections: list[tuple[int, float, float, float, str]],
    event_type: str = "spectrum.detections.v1",
) -> bytes:
    proto_dets = [
        spectrum_pb2.SpectrumDetection(
            detection_id=det_id,
            label=label,
            t_start=_ts(occurred_at),
            t_end=_ts(occurred_at + timedelta(milliseconds=262)),
            f_low_hz=f_low,
            f_high_hz=f_high,
            confidence=conf,
        )
        for label, f_low, f_high, conf, det_id in detections
    ]
    batch = spectrum_pb2.DetectionsPublished(
        frame_id=frame_id,
        sensor_id=sensor_id,
        session_id="sess-1",
        detector_model_version="yolo11n-v1",
        detections=proto_dets,
    )
    env = envelope_pb2.EventEnvelope(
        event_id=f"evt-{frame_id}",
        event_type=event_type,
        schema_version=1,
        occurred_at=_ts(occurred_at),
        producer="detector-svc",
        correlation_id=f"corr-{sensor_id}",
        payload=batch.SerializeToString(),
    )
    return env.SerializeToString()


def test_jamming_lifecycle_hysteresis_detect_and_clear() -> None:
    store = InMemoryAnomalyStore()
    pub = FakePublisher()
    metrics = AnomalyMetrics()
    rules = AnomalyRulesConfig(window_size=4, trigger_hits=2, clear_clean_frames=3, min_jammer_confidence=0.45)
    svc = AnomalyService(store=store, publisher=pub, rules=rules, metrics=metrics)

    t0 = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    jam = (spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE, 432_950_000.0, 433_050_000.0, 0.95, "d1")
    sig = (spectrum_pb2.DETECTION_LABEL_SIGNAL, 432_900_000.0, 432_920_000.0, 0.96, "s1")

    # 1. Tek jammer karesi -> henuz alarm yok (anti-flapping)
    d, c = svc.process_detections_envelope(_make_detections_envelope("S1", "f1", t0, [sig, jam]))
    assert d == [] and c == []

    # 2. Ikinci jammer karesi -> ew.jamming.detected.v1 tetiklenir!
    jam2 = (spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE, 432_948_000.0, 433_052_000.0, 0.92, "d2")
    d, c = svc.process_detections_envelope(_make_detections_envelope("S1", "f2", t0 + timedelta(seconds=1), [jam2]))
    assert len(d) == 1 and c == []
    assert d[0].sensor_id == "S1"
    assert d[0].score > 0.70
    assert d[0].evidence_detection_ids == ["d1", "d2"]
    anomaly_id = d[0].anomaly_id

    # 3. Jamming devam ederken tekrar alarm basmaz (dedup)
    d, c = svc.process_detections_envelope(_make_detections_envelope("S1", "f3", t0 + timedelta(seconds=2), [jam2]))
    assert d == [] and c == []

    # 4. 2 temiz kare -> henuz temizlenmez (clear_clean_frames=3)
    svc.process_detections_envelope(_make_detections_envelope("S1", "f4", t0 + timedelta(seconds=3), [sig]))
    d, c = svc.process_detections_envelope(_make_detections_envelope("S1", "f5", t0 + timedelta(seconds=4), []))
    assert d == [] and c == []

    # 5. 3. ardisik temiz kare -> ew.jamming.cleared.v1 yayinlanir!
    d, c = svc.process_detections_envelope(_make_detections_envelope("S1", "f6", t0 + timedelta(seconds=5), [sig]))
    assert d == [] and len(c) == 1
    assert c[0].anomaly_id == anomaly_id
    assert c[0].duration_sec == 5

    # Protobuf round-trip dogrulamasi
    det_env = build_jamming_detected_envelope(pub.detected[0][0], "corr-S1", "evt-f2", event_id="e-det")
    det_msg = jamming_pb2.JammingDetected()
    det_msg.ParseFromString(det_env.payload)
    assert det_env.event_type == "ew.jamming.detected.v1"
    assert det_msg.anomaly_id == anomaly_id

    clr_env = build_jamming_cleared_envelope(pub.cleared[0][0], "corr-S1", "evt-f6", event_id="e-clr")
    clr_msg = jamming_pb2.JammingCleared()
    clr_msg.ParseFromString(clr_env.payload)
    assert clr_env.event_type == "ew.jamming.cleared.v1"
    assert clr_msg.duration_sec == 5


def test_single_frame_glitch_and_normal_signals_produce_zero_false_positives() -> None:
    store = InMemoryAnomalyStore()
    pub = FakePublisher()
    svc = AnomalyService(store=store, publisher=pub)
    t0 = datetime(2026, 12, 1, 11, 0, 0, tzinfo=timezone.utc)

    # 10 kare boyunca normal sinyaller + 2 kez izole 1 karelik burst paraziti -> 0 yanlis alarm!
    for i in range(10):
        dets = [(spectrum_pb2.DETECTION_LABEL_SIGNAL, 433_000_000.0, 433_025_000.0, 0.96, f"sig-{i}")]
        if i in {2, 7}:
            dets.append((spectrum_pb2.DETECTION_LABEL_BURST, 433_040_000.0, 433_070_000.0, 0.90, f"burst-{i}"))
        svc.process_detections_envelope(_make_detections_envelope("S2", f"f-{i}", t0 + timedelta(seconds=i), dets))

    assert len(pub.detected) == 0


def test_golden_scenarios_nfr05_fp_and_fn_targets() -> None:
    """NFR-05 Altın Senaryo doğrulaması: Yanlış Alarm (FP) < %5, Kaçırma (FN) < %10."""
    # 20 temiz senaryo (ara sira tek karelik sahte tespitli) + 20 gercek jammer senaryosu (10 wideband + 10 sweep)
    fp = 0
    fn = 0
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)

    # 20 temiz senaryo (her biri 12 kare; bazilarinda 1 izole sahte tespit var)
    for sc in range(20):
        pub = FakePublisher()
        svc = AnomalyService(InMemoryAnomalyStore(), pub)
        for i in range(12):
            dets = [(spectrum_pb2.DETECTION_LABEL_SIGNAL, 433_000_000.0, 433_025_000.0, 0.95, f"s-{i}")]
            if sc % 2 == 0 and i == 4:
                dets.append((spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE, 433_010_000.0, 433_090_000.0, 0.70, "glitch"))
            svc.process_detections_envelope(_make_detections_envelope(f"CLEAN-{sc}", f"f-{i}", t0 + timedelta(seconds=i), dets))
        if len(pub.detected) > 0:
            fp += 1

    # 20 gercek jammer senaryosu (wideband_noise ve sweep)
    for sc in range(20):
        pub = FakePublisher()
        svc = AnomalyService(InMemoryAnomalyStore(), pub)
        lbl = spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE if sc < 10 else spectrum_pb2.DETECTION_LABEL_SWEEP
        for i in range(12):
            dets = [(spectrum_pb2.DETECTION_LABEL_SIGNAL, 432_900_000.0, 432_920_000.0, 0.94, f"s-{i}")]
            if 3 <= i <= 7:
                dets.append((lbl, 432_960_000.0, 433_060_000.0, 0.80, f"jam-{i}"))
            svc.process_detections_envelope(_make_detections_envelope(f"JAM-{sc}", f"f-{i}", t0 + timedelta(seconds=i), dets))
        if len(pub.detected) == 0:
            fn += 1

    fp_rate = fp / 20.0
    fn_rate = fn / 20.0
    assert fp_rate < 0.05  # NFR-05: FP < %5
    assert fn_rate < 0.10  # NFR-05: FN < %10


def test_decode_errors_config_formatter_and_http_obs(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = AnomalyService(InMemoryAnomalyStore(), FakePublisher())
    t0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        svc.process_detections_envelope(_make_detections_envelope("S1", "f1", t0, [], event_type="wrong.v1"))

    assert compute_band_bucket("sweep", 432_950_000.0, 433_050_000.0) == "sweep:433000k"

    monkeypatch.setenv("ANOMALY_HTTP_PORT", "8095")
    monkeypatch.setenv("ANOMALY_TRIGGER_HITS", "3")
    cfg = Settings.from_env()
    assert cfg.http_port == 8095
    assert cfg.rules.trigger_hits == 3

    rec = logging.LogRecord("anomaly_svc", logging.INFO, __file__, 1, "test", (), None)
    rec.anomaly_id = "anom-1"
    parsed = json.loads(JsonFormatter().format(rec))
    assert parsed["service"] == "anomaly-svc"
    assert parsed["anomaly_id"] == "anom-1"

    metrics = AnomalyMetrics()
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
            assert "kalkan_anomaly_jamming_detected_total" in r.read().decode("utf-8")
        with pytest.raises(urllib.error.HTTPError) as e404:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/unknown")
        assert e404.value.code == 404
    finally:
        srv.shutdown()
