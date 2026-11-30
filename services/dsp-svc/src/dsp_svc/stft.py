"""Saf NumPy + Pillow STFT/FFT ve spektrogram PNG motoru (FR-A05).

[NEDEN] Matplotlib yerine saf NumPy + Pillow + gömülü Inferno renk tablosu (LUT)
kullanıyoruz: konteyner boyutu ve RAM ~10 kat küçük kalır, işlem süresi kısalır ve
aynı 256'lık LUT Faz 7'de Rust sürümüne birebir taşınabilir.
"""

from __future__ import annotations

import io
import numpy as np
from PIL import Image

from dsp_svc.config import StftConfig

# [ÖĞREN] Inferno algısal olarak tekdüze (perceptually uniform) bir renk haritasıdır:
# Düşük güç (gürültü) koyu mor/siyah, orta sinyal kırmızı-turuncu, güçlü jammer parlak sarı-beyaz.
_INFERNO_STOPS = np.array(
    [
        [0.00, 0, 0, 4],
        [0.14, 40, 11, 84],
        [0.29, 101, 21, 110],
        [0.43, 159, 42, 99],
        [0.57, 212, 72, 66],
        [0.71, 245, 125, 21],
        [0.86, 250, 193, 39],
        [1.00, 252, 255, 164],
    ],
    dtype=np.float64,
)


def _build_inferno_lut() -> np.ndarray:
    grid = np.linspace(0.0, 1.0, 256)
    r = np.interp(grid, _INFERNO_STOPS[:, 0], _INFERNO_STOPS[:, 1])
    g = np.interp(grid, _INFERNO_STOPS[:, 0], _INFERNO_STOPS[:, 2])
    b = np.interp(grid, _INFERNO_STOPS[:, 0], _INFERNO_STOPS[:, 3])
    return np.stack([r, g, b], axis=1).astype(np.uint8)


INFERNO_LUT = _build_inferno_lut()


def _make_window(name: str, size: int) -> np.ndarray:
    if name == "hann":
        return np.hanning(size).astype(np.float32)
    if name == "hamming":
        return np.hamming(size).astype(np.float32)
    if name == "blackman":
        return np.blackman(size).astype(np.float32)
    if name == "rect":
        return np.ones(size, dtype=np.float32)
    raise ValueError(f"Desteklenmeyen pencere: {name}")


def decode_cf32(raw_bytes: bytes) -> np.ndarray:
    """Little-endian complex64 (<c8) ham baytları karmaşık NumPy dizisine çevirir."""
    if len(raw_bytes) == 0 or (len(raw_bytes) % 8) != 0:
        raise ValueError(f"Gecersiz cf32 bayt uzunlugu: {len(raw_bytes)} (8'in kati olmali)")
    return np.frombuffer(raw_bytes, dtype="<c8")


def compute_stft_power_db(iq: np.ndarray, config: StftConfig) -> np.ndarray:
    """Ham IQ dizisinden 2B güç spektrogramı (dB) matrisi [zaman_adimi, frekans_bin] üretir.

    [FORMÜL]
    1. Pencereleme: x_w[m, n] = x[m*hop + n] * w[n]
    2. Parseval-normalize FFT: X[m, k] = fftshift(FFT(x_w[m, :])) / sqrt(sum(w^2))
    3. Güç (dB): P_dB[m, k] = 10 * log10(|X[m, k]|^2 + 1e-12)
    [DİKKAT] `fftshift` ile frekans ekseni soldan sağa [-fs/2, +fs/2) sırasına getirilir.
    """
    config.validate()
    if len(iq) < config.fft_size:
        raise ValueError(
            f"IQ ornek sayisi ({len(iq)}) fft_size ({config.fft_size}) degerinden kucuk olamaz"
        )

    # [ÖĞREN] sliding_window_view Python döngüsü olmadan sıfır-kopya görünümler oluşturur.
    frames = np.lib.stride_tricks.sliding_window_view(iq, config.fft_size)[:: config.hop_size]
    win = _make_window(config.window, config.fft_size)
    win_norm = float(np.sqrt(np.sum(win.astype(np.float64) ** 2)))

    windowed = frames * win[None, :]
    spectrum = np.fft.fftshift(np.fft.fft(windowed, axis=1), axes=1) / win_norm
    power = (spectrum.real.astype(np.float64) ** 2) + (spectrum.imag.astype(np.float64) ** 2)
    power_db = 10.0 * np.log10(power + 1e-12)
    return power_db.astype(np.float32)


def render_spectrogram_png(power_db: np.ndarray, config: StftConfig) -> bytes:
    """2B dB matrisini sabit [db_min, db_max] ölçeğinde RGB PNG baytlarına çevirir.

    Yatay eksen (X): Frekans [f_start_hz .. f_end_hz]
    Dikey eksen (Y): Zaman [yukarıdan aşağıya: t_start .. t_end]
    """
    scaled = (power_db - config.db_min) / (config.db_max - config.db_min)
    indices = np.clip(np.rint(scaled * 255.0), 0, 255).astype(np.uint8)
    rgb = INFERNO_LUT[indices]

    img = Image.fromarray(rgb, mode="RGB")
    if img.size != (config.image_width, config.image_height):
        img = img.resize((config.image_width, config.image_height), Image.Resampling.BILINEAR)

    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def iq_bytes_to_spectrogram_png(raw_bytes: bytes, config: StftConfig) -> tuple[bytes, np.ndarray]:
    """Tek çağrıda ham .cf32 baytlarından hem PNG hem dB matrisini döner."""
    iq = decode_cf32(raw_bytes)
    power_db = compute_stft_power_db(iq, config)
    png_bytes = render_spectrogram_png(power_db, config)
    return png_bytes, power_db
