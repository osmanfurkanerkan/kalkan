"""detector-svc uygulama çekirdeği: SpectrogramFrameReady -> ONNX YOLO -> DetectionsPublished."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import logging
import time

from google.protobuf.message import DecodeError

from detector_svc.classifier_client import extract_baseband_iq_snippet
from detector_svc.coords import box_to_physical_detection
from detector_svc.metrics import DetectorMetrics
from detector_svc.ports import (
    ClassifierClientPort,
    DetectionPublisherPort,
    DetectorEnginePort,
    FrameDetectionsBatch,
    ObjectStorePort,
    PhysicalDetection,
)
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import spectrum_pb2

logger = logging.getLogger("detector_svc")


class DetectorService:
    """Saf iş mantığı: dış bağımlılıklar (MinIO, ONNX, Kafka) port arayüzlerinden enjekte edilir."""

    def __init__(
        self,
        store: ObjectStorePort,
        engine: DetectorEnginePort,
        publisher: DetectionPublisherPort,
        model_version: str,
        metrics: DetectorMetrics | None = None,
        classifier: ClassifierClientPort | None = None,
        iq_bucket: str = "kalkan-iq",
    ) -> None:
        self._store = store
        self._engine = engine
        self._publisher = publisher
        self._model_version = model_version
        self._metrics = metrics or DetectorMetrics()
        self._classifier = classifier
        self._iq_bucket = iq_bucket

    def process_frame_envelope(self, raw_envelope: bytes) -> FrameDetectionsBatch:
        e2e_start = time.perf_counter()

        try:
            env = envelope_pb2.EventEnvelope()
            env.ParseFromString(raw_envelope)
            if env.event_type != "spectrum.frames.v1":
                raise ValueError(f"Beklenmeyen event_type: {env.event_type}")

            frame = spectrum_pb2.SpectrogramFrameReady()
            frame.ParseFromString(env.payload)
            if not frame.frame_id or not frame.sensor_id or not frame.object_key:
                raise ValueError("SpectrogramFrameReady icinde zorunlu alan eksik")
        except (DecodeError, ValueError):
            self._metrics.errors_total.labels(stage="decode").inc()
            raise

        bucket = frame.bucket or "kalkan-spectrograms"
        try:
            png_bytes = self._store.get_bytes(bucket, frame.object_key)
        except Exception:
            self._metrics.errors_total.labels(stage="minio_read").inc()
            raise

        try:
            t0 = time.perf_counter()
            raw_boxes = self._engine.detect_png(png_bytes)
            self._metrics.inference_seconds.observe(time.perf_counter() - t0)
        except Exception:
            self._metrics.errors_total.labels(stage="inference").inc()
            raise

        if frame.HasField("frame_start"):
            frame_start = frame.frame_start.ToDatetime(tzinfo=timezone.utc)
        else:
            frame_start = datetime.now(timezone.utc)

        physical_detections: list[PhysicalDetection] = [
            box_to_physical_detection(
                box=box,
                frame_start=frame_start,
                duration_ms=int(frame.duration_ms),
                f_start_hz=float(frame.f_start_hz),
                f_end_hz=float(frame.f_end_hz),
            )
            for box in raw_boxes
        ]

        # [NEDEN] NFR-09 (Dayanıklılık): Yalnızca SIGNAL tespitleri için opsiyonel
        # classifier-svc çağrılır. IQ okuma veya gRPC çağrısı hata verse bile tespit
        # akışı ASLA durmaz; ilgili tespit modulation="" ile yoluna devam eder.
        if self._classifier is not None and any(d.label_name == "signal" for d in physical_detections):
            physical_detections = self._enrich_with_modulation(
                frame=frame,
                raw_boxes=raw_boxes,
                detections=physical_detections,
                correlation_id=env.correlation_id or env.event_id,
            )

        batch = FrameDetectionsBatch(
            frame_id=frame.frame_id,
            sensor_id=frame.sensor_id,
            session_id=frame.session_id,
            detector_model_version=self._model_version,
            detections=physical_detections,
        )

        # [DİKKAT] 0 tespit bile olsa olayı yayınlıyoruz; böylece Faz 5 anomaly-svc
        # "bu kare temizdi (temiz pencere)" sinyalini alıp aktif jammer alarmını kapatabilir (FR-A10).
        try:
            self._publisher.publish_detections(
                batch=batch,
                correlation_id=env.correlation_id or env.event_id,
                causation_id=env.event_id,
            )
        except Exception:
            self._metrics.errors_total.labels(stage="kafka_publish").inc()
            raise

        self._metrics.frames_processed_total.labels(sensor_id=frame.sensor_id).inc()
        for det in physical_detections:
            self._metrics.detections_total.labels(
                sensor_id=frame.sensor_id,
                label=det.label_name,
            ).inc()
        self._metrics.e2e_frame_seconds.observe(time.perf_counter() - e2e_start)

        logger.info(
            f"Spektrogram karesi analiz edildi ({len(physical_detections)} tespit, model={self._model_version})",
            extra={
                "correlation_id": env.correlation_id or env.event_id,
                "sensor_id": frame.sensor_id,
                "frame_id": frame.frame_id,
                "object_key": frame.object_key,
            },
        )
        return batch

    def _enrich_with_modulation(
        self,
        frame: spectrum_pb2.SpectrogramFrameReady,
        raw_boxes: list,
        detections: list[PhysicalDetection],
        correlation_id: str,
    ) -> list[PhysicalDetection]:
        if not frame.source_block_id or self._classifier is None:
            return detections

        iq_key = f"sensors/{frame.sensor_id}/{frame.session_id}/{frame.source_block_id}.cf32"
        try:
            raw_iq = self._store.get_bytes(self._iq_bucket, iq_key)
        except Exception:
            self._metrics.classifier_calls_total.labels(outcome="iq_missing").inc()
            return detections

        sample_rate_hz = max(1.0, float(frame.f_end_hz - frame.f_start_hz))
        enriched: list[PhysicalDetection] = []
        for raw_box, det in zip(raw_boxes, detections):
            if det.label_name != "signal":
                enriched.append(det)
                continue

            snippet = extract_baseband_iq_snippet(
                raw_iq_bytes=raw_iq,
                sample_rate_hz=sample_rate_hz,
                f_start_hz=float(frame.f_start_hz),
                f_end_hz=float(frame.f_end_hz),
                f_low_hz=det.f_low_hz,
                f_high_hz=det.f_high_hz,
                y1=raw_box.y1,
                y2=raw_box.y2,
            )
            pred, outcome = self._classifier.classify(
                iq_cf32=snippet,
                sample_rate_hz=sample_rate_hz,
                bandwidth_hz=max(1.0, det.f_high_hz - det.f_low_hz),
                correlation_id=correlation_id,
                sensor_id=frame.sensor_id,
                frame_id=frame.frame_id,
                detection_id=det.detection_id,
            )
            self._metrics.classifier_calls_total.labels(outcome=outcome).inc()
            if pred is not None:
                enriched.append(
                    replace(
                        det,
                        modulation=pred.modulation,
                        modulation_confidence=pred.confidence,
                    )
                )
            else:
                enriched.append(det)
        return enriched
