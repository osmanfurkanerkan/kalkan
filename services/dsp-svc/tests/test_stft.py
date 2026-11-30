"""STFT matematiksel doğruluk, fftshift piksel hizalama ve PNG testleri."""

from __future__ import annotations

import io
import numpy as np
from PIL import Image
import pytest

from dsp_svc.config import StftConfig
from dsp_svc.stft import (
    compute_stft_power_db,
    decode_cf32,
    iq_bytes_to_spectrogram_png,
    render_spectrogram_png,
)


def test_known_tone_peaks_at_exact_fftshift_frequency_column() -> None:
    """[DİKKAT] Faz 4 YOLO piksel -> Hz dönüşümünün temel doğrulaması:
    f_offset = +50 kHz (fs = 250 kHz) tonu yatay eksende tam x = 0.70 * width sütununda parlamalı.
    """
    fs = 250_000.0
    f_offset = 50_000.0
    n = 16_384
    t = np.arange(n, dtype=np.float64) / fs
    tone = np.exp(1j * 2.0 * np.pi * f_offset * t).astype(np.complex64)

    cfg = StftConfig(fft_size=1024, hop_size=256, window="hann", image_width=512, image_height=256)
    power_db = compute_stft_power_db(tone, cfg)

    # Beklenen FFT bin'i: (0.5 + 50k / 250k) * 1024 = 0.70 * 1024 = 716.8
    mean_spectrum = power_db.mean(axis=0)
    peak_bin = int(np.argmax(mean_spectrum))
    expected_bin = int(round((0.5 + f_offset / fs) * cfg.fft_size))
    assert abs(peak_bin - expected_bin) <= 2

    # PNG çıktısında da en parlak sütun 0.70 * 512 ≈ 358 piksel civarında olmalı
    png_bytes = render_spectrogram_png(power_db, cfg)
    img = Image.open(io.BytesIO(png_bytes))
    assert img.size == (512, 256)
    assert img.mode == "RGB"
    gray = np.asarray(img.convert("L"), dtype=np.float64)
    brightest_col = int(np.argmax(gray.mean(axis=0)))
    expected_col = int(round(0.70 * cfg.image_width))
    assert abs(brightest_col - expected_col) <= 3


@pytest.mark.parametrize("window", ["hann", "hamming", "blackman", "rect"])
def test_all_supported_windows_produce_valid_png(window: str) -> None:
    rng = np.random.default_rng(42)
    iq = ((rng.normal(0, 0.02, 8192) + 1j * rng.normal(0, 0.02, 8192))).astype("<c8")
    cfg = StftConfig(fft_size=512, hop_size=128, window=window, image_width=256, image_height=128)

    png_bytes, power_db = iq_bytes_to_spectrogram_png(iq.tobytes(), cfg)
    assert power_db.shape[1] == 512
    assert np.all(np.isfinite(power_db))

    img = Image.open(io.BytesIO(png_bytes))
    assert img.size == (256, 128)


def test_validation_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError, match="2'nin kuvveti"):
        StftConfig(fft_size=300).validate()
    with pytest.raises(ValueError, match="hop_size"):
        StftConfig(fft_size=256, hop_size=512).validate()
    with pytest.raises(ValueError, match="Desteklenmeyen pencere"):
        StftConfig(window="invalid").validate()
    with pytest.raises(ValueError, match="8'in kati"):
        decode_cf32(b"\x00\x01\x02")
    with pytest.raises(ValueError, match="kucuk olamaz"):
        compute_stft_power_db(np.zeros(100, dtype=np.complex64), StftConfig(fft_size=256))
