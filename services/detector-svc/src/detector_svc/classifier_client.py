"""detector-svc -> classifier-svc senkron gRPC istemcisi: Zaman Aşımı + Devre Kesici (NFR-09).

[ÖĞREN] Devre Kesici (Circuit Breaker) 3 durumlu bir dayanıklılık desenidir:
  - CLOSED   : Normal akış; her çağrı classifier-svc'ye gider.
  - OPEN     : Ardışık N hatadan sonra devre açılır; recovery_timeout bitene kadar
               ağ çağrısı HİÇ yapılmaz (fail-fast) ve detector-svc takılmaz.
  - HALF_OPEN: Bekleme süresi dolunca 1 deneme isteği gönderilir; başarılıysa CLOSED,
               başarısızsa yeniden OPEN durumuna geçer.
"""

from __future__ import annotations

import logging
import time
from typing import Callable

import grpc
import numpy as np

from detector_svc.ports import ClassifierClientPort, ModulationPrediction
from kalkan.spectrum.v1 import classifier_pb2, classifier_pb2_grpc

logger = logging.getLogger("detector_svc")


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 15.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._failure_threshold = max(1, failure_threshold)
        self._recovery_timeout_sec = max(0.01, recovery_timeout_sec)
        self._clock = clock
        self._state = "closed"
        self._consecutive_failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        if self._state == "open" and self._opened_at is not None:
            if (self._clock() - self._opened_at) >= self._recovery_timeout_sec:
                self._state = "half_open"
        return self._state

    def allow_request(self) -> bool:
        return self.state in {"closed", "half_open"}

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._opened_at = None
        self._state = "closed"

    def record_failure(self) -> None:
        self._consecutive_failures += 1
        if self._state == "half_open" or self._consecutive_failures >= self._failure_threshold:
            self._state = "open"
            self._opened_at = self._clock()


def extract_baseband_iq_snippet(
    raw_iq_bytes: bytes,
    sample_rate_hz: float,
    f_start_hz: float,
    f_end_hz: float,
    f_low_hz: float,
    f_high_hz: float,
    y1: float,
    y2: float,
    max_samples: int = 2048,
) -> bytes:
    """Ham IQ bloğundan tespit kutusuna ait sinyali sayısal aşağı çevrim (DDC) ile kesip çıkarır."""
    if len(raw_iq_bytes) < 64 or (len(raw_iq_bytes) % 8) != 0:
        return b""
    iq = np.frombuffer(raw_iq_bytes, dtype="<c8")
    n_total = len(iq)

    i0 = max(0, min(n_total - 1, int(round(y1 * n_total))))
    i1 = max(i0 + 1, min(n_total, int(round(y2 * n_total))))
    seg = iq[i0:i1]
    if len(seg) > max_samples:
        start = (len(seg) - max_samples) // 2
        seg = seg[start : start + max_samples]
    if len(seg) < 64:
        return b""

    frame_center = (f_start_hz + f_end_hz) / 2.0
    box_center = (f_low_hz + f_high_hz) / 2.0
    freq_offset_hz = box_center - frame_center
    bw_hz = max(4_000.0, f_high_hz - f_low_hz)

    t = np.arange(len(seg), dtype=np.float64) / sample_rate_hz
    shifted = seg.astype(np.complex128) * np.exp(-1j * 2.0 * np.pi * freq_offset_hz * t)
    spec = np.fft.fft(shifted)
    freqs = np.fft.fftfreq(len(seg), d=1.0 / sample_rate_hz)
    cutoff = max(bw_hz * 0.65, 6_000.0)
    filtered = np.fft.ifft(spec * (np.abs(freqs) <= cutoff))
    return filtered.astype("<c8").tobytes()


class GrpcClassifierClient(ClassifierClientPort):
    """Zaman aşımı + devre kesici korumalı gRPC modülasyon sınıflandırıcı istemcisi."""

    def __init__(
        self,
        target: str,
        timeout_sec: float = 0.15,
        breaker: CircuitBreaker | None = None,
        stub=None,
    ) -> None:
        self._target = target
        self._timeout_sec = timeout_sec
        self._breaker = breaker or CircuitBreaker(failure_threshold=3, recovery_timeout_sec=15.0)
        self._channel = None if stub is not None else grpc.insecure_channel(target)
        self._stub = stub or classifier_pb2_grpc.ModulationClassifierServiceStub(self._channel)

    @property
    def breaker_state(self) -> str:
        return self._breaker.state

    def classify(
        self,
        iq_cf32: bytes,
        sample_rate_hz: float,
        bandwidth_hz: float,
        correlation_id: str,
        sensor_id: str,
        frame_id: str,
        detection_id: str,
    ) -> tuple[ModulationPrediction | None, str]:
        """(Tahmin | None, outcome) döner. Hata durumunda ASLA istisna fırlatmaz (NFR-09)."""
        if not iq_cf32:
            return None, "empty_iq"
        if not self._breaker.allow_request():
            return None, "circuit_open"

        try:
            resp = self._stub.Classify(
                classifier_pb2.ClassifyRequest(
                    correlation_id=correlation_id,
                    sensor_id=sensor_id,
                    frame_id=frame_id,
                    detection_id=detection_id,
                    iq_cf32=iq_cf32,
                    sample_rate_hz=sample_rate_hz,
                    bandwidth_hz=bandwidth_hz,
                ),
                timeout=self._timeout_sec,
            )
            self._breaker.record_success()
            return (
                ModulationPrediction(
                    modulation=resp.modulation,
                    confidence=float(resp.confidence),
                    model_version=resp.model_version,
                ),
                "ok",
            )
        except Exception as exc:
            self._breaker.record_failure()
            logger.warning(
                f"classifier-svc cagrisi basarisiz (breaker={self._breaker.state}): {exc}",
                extra={"correlation_id": correlation_id, "sensor_id": sensor_id, "frame_id": frame_id},
            )
            return None, "error"

    def close(self) -> None:
        if self._channel is not None:
            self._channel.close()
