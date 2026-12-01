"""detector-svc uygulama çekirdeği: SpectrogramFrameReady -> ONNX YOLO -> DetectionsPublished."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import time

from google.protobuf.message import DecodeError

from detector_svc.coords import box_to_physical_detection
from detector_svc.metrics import DetectorMetrics
from detector_svc.ports import (
    DetectionPublisherPort,
    DetectorEnginePort,
    FrameDetectionsBatch,
    ObjectStorePort,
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
    ) -> None:
        self._store = store
        self._engine = engine
        self._publisher = publisher
        self._model_version = model_version
        self._metrics = metrics or DetectorMetrics()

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

        physical_detections = [
            box_to_physical_detection(
                box=box,
                frame_start=frame_start,
                duration_ms=int(frame.duration_ms),
                f_start_hz=float(frame.f_start_hz),
                f_end_hz=float(frame.f_end_hz),
            )
            for box in raw_boxes
        ]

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
