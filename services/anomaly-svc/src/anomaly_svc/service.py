"""Durumlu akış işleme (Stateful Stream Processing) jamming anomali motoru (FR-A09, FR-A10, NFR-05).

[ÖĞREN] Histerezis (Hysteresis / Anti-Flapping) Kuralı:
  - Tek karelik rastgele yanlış bir YOLO kutusu HEMEN kırmızı alarm çalmaz.
  - Tetikleme: Son `window_size` (vars. 4) karede en az `trigger_hits` (vars. 2) kez
    yüksek güvenli `wideband_noise` veya `sweep` görülürse -> `ew.jamming.detected.v1`.
  - Temizleme: Aktif alarm varken ardışık `clear_clean_frames` (vars. 3) temiz kare
    gelirse -> `ew.jamming.cleared.v1`.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import logging
import uuid

from google.protobuf.message import DecodeError

from anomaly_svc.config import AnomalyRulesConfig
from anomaly_svc.metrics import AnomalyMetrics
from anomaly_svc.ports import (
    ActiveAnomalyState,
    AnomalyStateStorePort,
    JammingClearedEvent,
    JammingDetectedEvent,
    JammingPublisherPort,
    WindowSample,
)
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2

logger = logging.getLogger("anomaly_svc")

_JAMMER_LABEL_NAMES: dict[int, str] = {
    spectrum_pb2.DETECTION_LABEL_WIDEBAND_NOISE: "wideband_noise",
    spectrum_pb2.DETECTION_LABEL_SWEEP: "sweep",
    spectrum_pb2.DETECTION_LABEL_BURST: "burst",
}


def compute_band_bucket(label_name: str, f_low_hz: float, f_high_hz: float) -> str:
    """Frekans kaymalarında aynı jammer'ı aynı Redis anahtarında tutan kaba bant kovası (100 kHz)."""
    center_hz = (f_low_hz + f_high_hz) / 2.0
    bucket_100khz = int(round(center_hz / 100_000.0)) * 100
    return f"{label_name}:{bucket_100khz}k"


class AnomalyService:
    def __init__(
        self,
        store: AnomalyStateStorePort,
        publisher: JammingPublisherPort,
        rules: AnomalyRulesConfig | None = None,
        metrics: AnomalyMetrics | None = None,
    ) -> None:
        self._store = store
        self._publisher = publisher
        self._rules = rules or AnomalyRulesConfig()
        self._metrics = metrics or AnomalyMetrics()

    def process_detections_envelope(
        self,
        raw_envelope: bytes,
    ) -> tuple[list[JammingDetectedEvent], list[JammingClearedEvent]]:
        try:
            env = envelope_pb2.EventEnvelope()
            env.ParseFromString(raw_envelope)
            if env.event_type != "spectrum.detections.v1":
                raise ValueError(f"Beklenmeyen event_type: {env.event_type}")

            batch = spectrum_pb2.DetectionsPublished()
            batch.ParseFromString(env.payload)
            if not batch.sensor_id or not batch.frame_id:
                raise ValueError("DetectionsPublished icinde sensor_id/frame_id eksik")
        except (DecodeError, ValueError):
            self._metrics.errors_total.labels(stage="decode").inc()
            raise

        now = (
            env.occurred_at.ToDatetime(tzinfo=timezone.utc)
            if env.HasField("occurred_at") and (env.occurred_at.seconds > 0 or env.occurred_at.nanos > 0)
            else datetime.now(timezone.utc)
        )
        corr_id = env.correlation_id or env.event_id
        caus_id = env.event_id

        # Bu karedeki jammer adaylarını kova bazında en yüksek güvenli tespitle grupla
        hits_by_bucket: dict[str, tuple[str, spectrum_pb2.SpectrumDetection]] = {}
        for det in batch.detections:
            label_name = _JAMMER_LABEL_NAMES.get(det.label)
            if label_name is None:
                continue  # Normal SIGNAL tespitleri jamming alarmi uretmez
            if det.confidence < self._rules.min_jammer_confidence:
                continue

            bucket = compute_band_bucket(label_name, det.f_low_hz, det.f_high_hz)
            prev = hits_by_bucket.get(bucket)
            if prev is None or det.confidence > prev[1].confidence:
                hits_by_bucket[bucket] = (label_name, det)

        tracked_buckets = self._store.list_tracked_buckets(batch.sensor_id) | set(hits_by_bucket.keys())
        emitted_detected: list[JammingDetectedEvent] = []
        emitted_cleared: list[JammingClearedEvent] = []

        for bucket in sorted(tracked_buckets):
            hit_entry = hits_by_bucket.get(bucket)
            if hit_entry is not None:
                label_name, det = hit_entry
                det_ts = (
                    det.t_start.ToDatetime(tzinfo=timezone.utc)
                    if det.HasField("t_start") and (det.t_start.seconds > 0 or det.t_start.nanos > 0)
                    else now
                )
                sample = WindowSample(
                    frame_id=batch.frame_id,
                    hit=True,
                    confidence=float(det.confidence),
                    detection_id=det.detection_id,
                    f_low_hz=float(det.f_low_hz),
                    f_high_hz=float(det.f_high_hz),
                    observed_at_iso=det_ts.isoformat(),
                )
            else:
                label_name = bucket.split(":", 1)[0]
                sample = WindowSample(
                    frame_id=batch.frame_id,
                    hit=False,
                    confidence=0.0,
                    detection_id="",
                    f_low_hz=0.0,
                    f_high_hz=0.0,
                    observed_at_iso=now.isoformat(),
                )

            window = self._store.append_window_sample(
                sensor_id=batch.sensor_id,
                band_bucket=bucket,
                sample=sample,
                max_len=self._rules.window_size,
                ttl_sec=self._rules.state_ttl_sec,
            )
            active = self._store.get_active(batch.sensor_id, bucket)

            required_hits = (
                self._rules.burst_trigger_hits if label_name == "burst" else self._rules.trigger_hits
            )
            hit_samples = [s for s in window if s.hit]

            if active is None:
                if len(hit_samples) >= required_hits and sample.hit:
                    # [FORMÜL] Şüphe skoru: pencere yoğunluğu (%40) + ortalama YOLO güveni (%60)
                    hit_ratio = len(hit_samples) / max(1, len(window))
                    mean_conf = sum(s.confidence for s in hit_samples) / len(hit_samples)
                    score = round(min(1.0, 0.4 * hit_ratio + 0.6 * mean_conf), 4)
                    excess_power_db = round(6.0 + 14.0 * score, 2)

                    f_low = min(s.f_low_hz for s in hit_samples)
                    f_high = max(s.f_high_hz for s in hit_samples)
                    first_seen = datetime.fromisoformat(hit_samples[0].observed_at_iso)
                    evidence_ids = [s.detection_id for s in hit_samples if s.detection_id]
                    anomaly_id = str(uuid.uuid4())

                    detected_evt = JammingDetectedEvent(
                        anomaly_id=anomaly_id,
                        sensor_id=batch.sensor_id,
                        f_low_hz=f_low,
                        f_high_hz=f_high,
                        score=score,
                        excess_power_db=excess_power_db,
                        first_seen=first_seen,
                        evidence_detection_ids=evidence_ids,
                        detector_model_version=batch.detector_model_version or "unknown",
                    )
                    self._publisher.publish_detected(detected_evt, corr_id, caus_id)

                    new_state = ActiveAnomalyState(
                        anomaly_id=anomaly_id,
                        sensor_id=batch.sensor_id,
                        band_bucket=bucket,
                        f_low_hz=f_low,
                        f_high_hz=f_high,
                        first_seen_iso=first_seen.isoformat(),
                        clean_streak=0,
                        detector_model_version=detected_evt.detector_model_version,
                    )
                    self._store.save_active(new_state, self._rules.state_ttl_sec)
                    self._metrics.jamming_detected_total.labels(
                        sensor_id=batch.sensor_id,
                        band_bucket=bucket,
                    ).inc()
                    self._metrics.active_anomalies.inc()
                    emitted_detected.append(detected_evt)

                    logger.warning(
                        f"JAMMING TESPIT EDILDI: sensor={batch.sensor_id} bucket={bucket} score={score}",
                        extra={"correlation_id": corr_id, "sensor_id": batch.sensor_id, "anomaly_id": anomaly_id},
                    )
            else:
                if sample.hit:
                    # Jamming devam ediyor -> temiz sayacı sıfırla, tekrar alarm basma
                    refreshed = replace(
                        active,
                        clean_streak=0,
                        f_low_hz=min(active.f_low_hz, sample.f_low_hz),
                        f_high_hz=max(active.f_high_hz, sample.f_high_hz),
                    )
                    self._store.save_active(refreshed, self._rules.state_ttl_sec)
                else:
                    next_clean = active.clean_streak + 1
                    if next_clean >= self._rules.clear_clean_frames:
                        first_seen_dt = datetime.fromisoformat(active.first_seen_iso)
                        duration_sec = max(0, int(round((now - first_seen_dt).total_seconds())))
                        cleared_evt = JammingClearedEvent(
                            anomaly_id=active.anomaly_id,
                            sensor_id=batch.sensor_id,
                            cleared_at=now,
                            duration_sec=duration_sec,
                        )
                        self._publisher.publish_cleared(cleared_evt, corr_id, caus_id)
                        self._store.delete_active(batch.sensor_id, bucket)
                        self._metrics.jamming_cleared_total.labels(
                            sensor_id=batch.sensor_id,
                            band_bucket=bucket,
                        ).inc()
                        self._metrics.active_anomalies.dec()
                        emitted_cleared.append(cleared_evt)

                        logger.info(
                            f"JAMMING SONA ERDI: sensor={batch.sensor_id} bucket={bucket} duration={duration_sec}s",
                            extra={
                                "correlation_id": corr_id,
                                "sensor_id": batch.sensor_id,
                                "anomaly_id": active.anomaly_id,
                            },
                        )
                    else:
                        self._store.save_active(
                            replace(active, clean_streak=next_clean),
                            self._rules.state_ttl_sec,
                        )

        self._metrics.frames_processed_total.labels(sensor_id=batch.sensor_id).inc()
        return emitted_detected, emitted_cleared
