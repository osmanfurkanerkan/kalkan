"""RF/IQ modülasyon tanıma için 12 fiziksel öznitelik çıkarıcı (Swami-Sadler kümülantları + anlık parametreler).

[ÖĞREN] Bu özniteliklerin tamamı taşıyıcı faz kaymasına (carrier phase offset) ve
sinyal gücüne (amplitude scale) karşı değişmezdir (invariant):
  - BPSK : |C20| ~= 1.0, |C40| ~= 2.0, sabit zarf
  - QPSK : |C20| ~= 0.0, |C40| ~= 1.0, sabit zarf
  - 16QAM: |C20| ~= 0.0, |C40| ~= 0.68, değişken genlik (yüksek amp_std ve PAPR)
  - FM   : |C20| ~= 0.0, |C40| ~= 0.0, sabit zarf, sürekli anlık frekans değişimi
"""

from __future__ import annotations

import numpy as np

MODULATION_CLASSES: tuple[str, ...] = ("BPSK", "QPSK", "16QAM", "FM")
NUM_FEATURES: int = 12


def decode_iq_cf32(raw_bytes: bytes) -> np.ndarray:
    """Little-endian complex64 (<c8) bayt dizisini NumPy karmaşık dizisine çevirir."""
    if len(raw_bytes) < 64 or (len(raw_bytes) % 8) != 0:
        raise ValueError(f"Gecersiz IQ bayt uzunlugu: {len(raw_bytes)} (en az 64 bayt ve 8'in kati olmali)")
    return np.frombuffer(raw_bytes, dtype="<c8")


def extract_rf_features(iq: np.ndarray) -> np.ndarray:
    """Karmaşık taban bandı IQ dizisinden 12 elemanlı float32 öznitelik vektörü üretir."""
    z = np.asarray(iq, dtype=np.complex128)
    z = z - np.mean(z)
    power = float(np.mean(np.abs(z) ** 2))
    if power <= 1e-18:
        return np.zeros(NUM_FEATURES, dtype=np.float32)

    # Birim güce normalize et: E[|z|^2] = 1
    z = z / np.sqrt(power)

    # [FORMÜL] 2. ve 4. derece yüksek mertebeli kümülantlar (Higher-Order Cumulants — HOC)
    m20 = np.mean(z**2)
    m21 = float(np.mean(np.abs(z) ** 2))  # ~= 1.0
    m40 = np.mean(z**4)
    m41 = np.mean((z**3) * np.conj(z))
    m42 = float(np.mean(np.abs(z) ** 4))

    c20_abs = float(np.abs(m20))
    c40_abs = float(np.abs(m40 - 3.0 * (m20**2)))
    c41_abs = float(np.abs(m41 - 3.0 * m20 * m21))
    c42_val = float(m42 - (c20_abs**2) - 2.0 * (m21**2))

    # Anlık genlik (envelope) istatistikleri
    amp = np.abs(z)
    amp_mean = float(np.mean(amp))
    amp_std = float(np.std(amp))
    amp_centered = amp - amp_mean
    amp_kurt = float(np.mean(amp_centered**4) / ((amp_std**4) + 1e-9))
    papr_db = float(10.0 * np.log10(float(np.max(amp**2)) / max(m21, 1e-12) + 1e-12))

    # Anlık frekans (faz türevi): dtheta[n] = angle(z[n] * conj(z[n-1]))
    prod = z[1:] * np.conj(z[:-1])
    inst_freq = np.angle(prod)
    if_std = float(np.std(inst_freq))
    if_abs_mean = float(np.mean(np.abs(inst_freq)))
    if_centered = inst_freq - float(np.mean(inst_freq))
    if_kurt = float(np.mean(if_centered**4) / ((if_std**4) + 1e-9))
    phase_zero_frac = float(np.mean(np.abs(inst_freq) < 0.15))

    # Spektral düzlük (Wiener entropisi): geometrik ort / aritmetik ort
    spec_pow = np.abs(np.fft.fft(z * np.hanning(len(z)))) ** 2 + 1e-12
    spec_flatness = float(np.exp(np.mean(np.log(spec_pow))) / np.mean(spec_pow))

    feats = np.array(
        [
            c20_abs,
            c40_abs,
            c41_abs,
            c42_val,
            amp_std,
            min(amp_kurt, 20.0) / 10.0,
            papr_db / 10.0,
            if_std,
            if_abs_mean,
            min(if_kurt, 40.0) / 10.0,
            phase_zero_frac,
            spec_flatness,
        ],
        dtype=np.float32,
    )
    return np.nan_to_num(feats, nan=0.0, posinf=5.0, neginf=-5.0)
