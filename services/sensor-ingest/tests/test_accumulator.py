"""BlockAccumulator ve IqChunk doğrulama birim testleri."""

from datetime import datetime, timedelta, timezone
import pytest

from sensor_ingest.domain import BYTES_PER_SAMPLE, BlockAccumulator, IqChunk


def _make_chunk(
    sample_count: int,
    sensor_id: str = "S1",
    session_id: str = "sess-1",
    seq: int = 0,
    captured_at: datetime | None = None,
    sample_rate_hz: float = 1000.0,
) -> IqChunk:
    ts = captured_at or datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    return IqChunk(
        sensor_id=sensor_id,
        session_id=session_id,
        sequence_number=seq,
        captured_at=ts,
        center_freq_hz=433_000_000.0,
        sample_rate_hz=sample_rate_hz,
        iq_bytes=b"\x01\x02\x03\x04\x05\x06\x07\x08" * sample_count,
        sample_count=sample_count,
    )


def test_accumulator_slices_variable_chunks_into_fixed_blocks_and_advances_time() -> None:
    acc = BlockAccumulator(block_samples=100)
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    # 60 örnek henüz 100'lük bloğu doldurmaz
    assert acc.push(_make_chunk(60, seq=0, captured_at=t0, sample_rate_hz=1000.0)) == []

    # +190 örnek -> toplam 250 örnek = 2 tam blok (100+100) + 50 örnek tamponda kalır
    blocks = acc.push(_make_chunk(190, seq=1, captured_at=t0, sample_rate_hz=1000.0))
    assert len(blocks) == 2

    assert blocks[0].sample_count == 100
    assert blocks[0].byte_size == 100 * BYTES_PER_SAMPLE
    assert blocks[0].start_ts == t0
    assert blocks[0].duration_ms == 100
    assert blocks[0].object_key.startswith("sensors/S1/sess-1/")
    assert blocks[0].object_key.endswith(".cf32")

    # [FORMÜL] 100 örnek / 1000 Hz = 0.1 saniye ilerleme
    assert blocks[1].start_ts == t0 + timedelta(milliseconds=100)

    # Akış sonu flush kalan 50 örneği döndürmeli
    tail = acc.flush()
    assert tail is not None
    assert tail.sample_count == 50
    assert tail.start_ts == t0 + timedelta(milliseconds=200)
    assert acc.flush() is None


def test_chunk_rejects_mismatched_byte_length() -> None:
    bad = IqChunk(
        sensor_id="S1",
        session_id="sess-1",
        sequence_number=0,
        captured_at=datetime.now(timezone.utc),
        center_freq_hz=433e6,
        sample_rate_hz=2e6,
        iq_bytes=b"\x00" * 10,  # 2 örnek = 16 byte olmalıydı
        sample_count=2,
    )
    with pytest.raises(ValueError, match="IQ byte boyutu tutarsiz"):
        bad.validate()


def test_accumulator_rejects_sensor_change_in_same_stream() -> None:
    acc = BlockAccumulator(block_samples=100)
    acc.push(_make_chunk(50, sensor_id="S1"))
    with pytest.raises(ValueError, match="sensor_id veya session_id degisemez"):
        acc.push(_make_chunk(50, sensor_id="S2"))
