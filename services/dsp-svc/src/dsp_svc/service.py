"""dsp-svc çekirdek iş akışı: IQ bloğu indir -> STFT -> PNG yükle -> Kafka olayı bas."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import time
import uuid

from dsp_svc.config import StftConfig
from dsp_svc.metrics import DspMetrics
from dsp_svc.ports import FrameEventPublisher, ObjectStore, SpectrogramFrameMeta
from dsp_svc.stft import iq_bytes_to_spectrogram_png
from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import ingest_pb2

logger = logging.getLogger("dsp_svc")


class DspService:
    def __init__(
        self,
        store: ObjectStore,
        publisher: FrameEventPublisher,
        spectrogram_bucket: str,
        stft_config: StftConfig,
        metrics: DspMetrics | None = None,
    ) -> None:
        self._store = store
        self._publisher = publisher
        self._spectrogram_bucket = spectrogram_bucket
        self._stft_config = stft_config
        self._metrics = metrics or DspMetrics()

    def process_iq_block_envelope(self, raw_envelope_bytes: bytes) -> SpectrogramFrameMeta:
        e2e_start = time.perf_counter()

        env = envelope_pb2.EventEnvelope()
        env.ParseFromString(raw_envelope_bytes)
        if env.event_type != "spectrum.iq.blocks.v1":
            raise ValueError(f"Beklenmeyen olay turu: {env.event_type}")

        block_msg = ingest_pb2.IqBlockStored()
        block_msg.ParseFromString(env.payload)

        try:
            iq_bytes = self._store.get_bytes(block_msg.bucket, block_msg.object_key)
        except Exception:
            self._metrics.errors_total.labels(stage="minio_get").inc()
            raise

        compute_start = time.perf_counter()
        try:
            png_bytes, _ = iq_bytes_to_spectrogram_png(iq_bytes, self._stft_config)
        except Exception:
            self._metrics.errors_total.labels(stage="stft_compute").inc()
            raise
        self._metrics.compute_seconds.observe(time.perf_counter() - compute_start)

        frame_id = str(uuid.uuid4())
        frame_start = (
            block_msg.start_ts.ToDatetime(tzinfo=timezone.utc)
            if block_msg.HasField("start_ts")
            else datetime.now(timezone.utc)
        )
        half_bw = block_msg.sample_rate_hz / 2.0
        object_key = f"frames/{block_msg.sensor_id}/{block_msg.session_id}/{frame_id}.png"

        meta = SpectrogramFrameMeta(
            frame_id=frame_id,
            sensor_id=block_msg.sensor_id,
            session_id=block_msg.session_id,
            source_block_id=block_msg.block_id,
            frame_start=frame_start,
            duration_ms=max(1, block_msg.duration_ms),
            f_start_hz=block_msg.center_freq_hz - half_bw,
            f_end_hz=block_msg.center_freq_hz + half_bw,
            fft_size=self._stft_config.fft_size,
            hop_size=self._stft_config.hop_size,
            image_width_px=self._stft_config.image_width,
            image_height_px=self._stft_config.image_height,
            bucket=self._spectrogram_bucket,
            object_key=object_key,
        )

        # [DİKKAT] Claim-Check sırası: Önce spektrogram PNG MinIO'ya yüklenir;
        #          başarısız olursa `spectrum.frames.v1` olayı ASLA yayınlanmaz.
        try:
            self._store.put_bytes(
                bucket=meta.bucket,
                key=meta.object_key,
                data=png_bytes,
                content_type="image/png",
            )
        except Exception:
            self._metrics.errors_total.labels(stage="minio_put").inc()
            raise

        try:
            self._publisher.publish_frame_ready(
                meta=meta,
                correlation_id=env.correlation_id or str(uuid.uuid4()),
                causation_id=env.event_id,
            )
        except Exception:
            self._metrics.errors_total.labels(stage="kafka_publish").inc()
            raise

        self._metrics.e2e_block_seconds.observe(time.perf_counter() - e2e_start)
        self._metrics.frames_produced_total.labels(sensor_id=meta.sensor_id).inc()
        logger.info(
            "Spektrogram uretildi",
            extra={
                "correlation_id": env.correlation_id,
                "sensor_id": meta.sensor_id,
                "frame_id": meta.frame_id,
                "object_key": meta.object_key,
            },
        )
        return meta
