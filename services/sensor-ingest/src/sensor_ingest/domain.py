"""Saf alan (domain) modelleri ve sabit boyutlu IQ blok biriktiricisi.

[ÖĞREN] Bu dosya gRPC, MinIO veya Kafka'ya hiçbir bağımlılık içermez (Clean Architecture).
Bu sayede çekirdek bloklama mantığı milisaniyeler içinde saf birim testleriyle doğrulanır.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

# [FORMÜL] Her IQ örneği 2 adet 32-bit float (I ve Q) = 8 byte (complex64) yer kaplar.
BYTES_PER_SAMPLE = 8


@dataclass(frozen=True)
class IqChunk:
    """Sensörden veya simülatörden gelen tek bir ham IQ akış parçası."""

    sensor_id: str
    session_id: str
    sequence_number: int
    captured_at: datetime
    center_freq_hz: float
    sample_rate_hz: float
    iq_bytes: bytes
    sample_count: int

    def validate(self) -> None:
        if not self.sensor_id:
            raise ValueError("sensor_id bos olamaz")
        if not self.session_id:
            raise ValueError("session_id bos olamaz")
        if self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz pozitif olmalidir")
        if self.sample_count <= 0:
            raise ValueError("sample_count pozitif olmalidir")
        expected_bytes = self.sample_count * BYTES_PER_SAMPLE
        if len(self.iq_bytes) != expected_bytes:
            raise ValueError(
                f"IQ byte boyutu tutarsiz: beklenen={expected_bytes}, gelen={len(self.iq_bytes)}"
            )


@dataclass(frozen=True)
class IqBlock:
    """MinIO'ya yazılmaya hazır, sabit boyutlu (veya akış sonu flush) ham IQ bloğu."""

    block_id: str
    sensor_id: str
    session_id: str
    start_ts: datetime
    duration_ms: int
    center_freq_hz: float
    sample_rate_hz: float
    sample_count: int
    payload_bytes: bytes
    object_key: str

    @property
    def byte_size(self) -> int:
        return len(self.payload_bytes)


@dataclass(frozen=True)
class StreamSummary:
    """Bir gRPC IQ akışı bittiğinde göndericiye dönen özet."""

    sensor_id: str
    session_id: str
    blocks_stored: int
    total_samples: int


class BlockAccumulator:
    """Değişken boyutta gelen IQ parçalarını sabit boyutlu bloklara böler.

    [NEDEN] Aşağı akıştaki `dsp-svc` (STFT/FFT) sabit boyutlu bloklarla çok daha
    öngörülebilir bellek ve zaman penceresiyle çalışır (FR-A04).
    """

    def __init__(self, block_samples: int) -> None:
        if block_samples <= 0:
            raise ValueError("block_samples pozitif olmalidir")
        self._block_samples = block_samples
        self._block_bytes = block_samples * BYTES_PER_SAMPLE
        self._buffer = bytearray()
        self._sensor_id: str = ""
        self._session_id: str = ""
        self._center_freq_hz: float = 0.0
        self._sample_rate_hz: float = 0.0
        self._buffer_start_ts: datetime | None = None

    def push(self, chunk: IqChunk) -> list[IqBlock]:
        """Yeni IQ parçasını tampona ekler; dolan tüm sabit blokları sırayla döner."""
        chunk.validate()

        if not self._sensor_id:
            self._sensor_id = chunk.sensor_id
            self._session_id = chunk.session_id
            self._center_freq_hz = chunk.center_freq_hz
            self._sample_rate_hz = chunk.sample_rate_hz
        elif chunk.sensor_id != self._sensor_id or chunk.session_id != self._session_id:
            raise ValueError("Ayni gRPC akisinda sensor_id veya session_id degisemez")

        if self._buffer_start_ts is None:
            ts = chunk.captured_at
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            self._buffer_start_ts = ts

        self._buffer.extend(chunk.iq_bytes)

        ready_blocks: list[IqBlock] = []
        while len(self._buffer) >= self._block_bytes:
            raw = bytes(self._buffer[: self._block_bytes])
            del self._buffer[: self._block_bytes]
            block = self._build_block(raw, self._block_samples)
            ready_blocks.append(block)

            # [FORMÜL] Bir sonraki bloğun başlangıç zamanı = önceki başlangıç + (örnek_sayısı / örnekleme_hızı)
            delta_sec = self._block_samples / self._sample_rate_hz
            self._buffer_start_ts = self._buffer_start_ts + timedelta(seconds=delta_sec)

        return ready_blocks

    def flush(self) -> IqBlock | None:
        """Akış kapandığında tamponda kalan (blok boyutundan küçük) son örnekleri döndürür."""
        if not self._buffer or self._buffer_start_ts is None:
            return None
        remaining_samples = len(self._buffer) // BYTES_PER_SAMPLE
        raw = bytes(self._buffer)
        self._buffer.clear()
        return self._build_block(raw, remaining_samples)

    def _build_block(self, payload: bytes, sample_count: int) -> IqBlock:
        assert self._buffer_start_ts is not None
        block_id = str(uuid.uuid4())
        # [FORMÜL] Blok süresi (ms) = (örnek_sayısı / örnekleme_hızı_Hz) * 1000
        duration_ms = max(1, int(round((sample_count / self._sample_rate_hz) * 1000.0)))
        object_key = f"sensors/{self._sensor_id}/{self._session_id}/{block_id}.cf32"
        return IqBlock(
            block_id=block_id,
            sensor_id=self._sensor_id,
            session_id=self._session_id,
            start_ts=self._buffer_start_ts,
            duration_ms=duration_ms,
            center_freq_hz=self._center_freq_hz,
            sample_rate_hz=self._sample_rate_hz,
            sample_count=sample_count,
            payload_bytes=payload,
            object_key=object_key,
        )
