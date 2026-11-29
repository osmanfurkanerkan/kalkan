"""NumPy tabanlı sentetik IQ dalga biçimi (waveform) üreteçleri (FR-A03).

[ÖĞREN] Tüm dalga biçimleri karmaşık taban bandı (complex baseband) `np.complex64`
biçiminde üretilir. NumPy vektörel işlemleri altta C ile koştuğu için saf Python
döngülerinden onlarca kat hızlıdır.
"""

from __future__ import annotations

import numpy as np

from signal_sim.scenario import SensorScenario, SignalSpec


def generate_awgn(n_samples: int, power: float, rng: np.random.Generator) -> np.ndarray:
    """Karmaşık beyaz Gauss gürültüsü (AWGN) üretir.

    [FORMÜL] Toplam ortalama güç P = E[|I + jQ|^2] = Var(I) + Var(Q) olduğundan
             I ve Q bileşenlerinin her birinin standart sapması sqrt(P / 2) olur.
    """
    std = np.sqrt(power / 2.0)
    i = rng.normal(0.0, std, size=n_samples)
    q = rng.normal(0.0, std, size=n_samples)
    return (i + 1j * q).astype(np.complex64)


def _normalize_to_power(iq: np.ndarray, target_power: float) -> np.ndarray:
    current_power = float(np.mean(np.abs(iq) ** 2))
    if current_power <= 1e-18:
        return iq.astype(np.complex64)
    scale = np.sqrt(target_power / current_power)
    return (iq * scale).astype(np.complex64)


def _freq_shift(iq: np.ndarray, freq_offset_hz: float, sample_rate_hz: float, t0_sec: float) -> np.ndarray:
    """[FORMÜL] Taban bandı sinyali f_offset kadar frekansta kaydırmak için
    karmaşık üstel taşıyıcı ile çarpılır: s_shifted(t) = s(t) * exp(j * 2*pi * f_offset * t)
    """
    n = len(iq)
    t = t0_sec + np.arange(n, dtype=np.float64) / sample_rate_hz
    carrier = np.exp(1j * 2.0 * np.pi * freq_offset_hz * t)
    return (iq * carrier).astype(np.complex64)


def _generate_psk_or_qam(
    kind: str,
    n_samples: int,
    bandwidth_hz: float,
    sample_rate_hz: float,
    rng: np.random.Generator,
) -> np.ndarray:
    sps = max(2, int(round(sample_rate_hz / max(bandwidth_hz, 1.0))))
    n_symbols = int(np.ceil(n_samples / sps))

    if kind == "bpsk":
        symbols = rng.choice(np.array([-1.0 + 0j, 1.0 + 0j]), size=n_symbols)
    elif kind == "qpsk":
        constellation = np.array([1 + 1j, 1 - 1j, -1 + 1j, -1 - 1j]) / np.sqrt(2.0)
        symbols = rng.choice(constellation, size=n_symbols)
    elif kind == "16qam":
        levels = np.array([-3.0, -1.0, 1.0, 3.0])
        grid = (levels[:, None] + 1j * levels[None, :]).ravel() / np.sqrt(10.0)
        symbols = rng.choice(grid, size=n_symbols)
    else:  # pragma: no cover
        raise ValueError(f"Beklenmeyen modulasyon: {kind}")

    # Her sembolü `sps` örnek boyunca tekrarlayıp basit yumuşatma (boxcar) uygula
    baseband = np.repeat(symbols, sps)[:n_samples]
    return baseband.astype(np.complex64)


def _generate_fm(
    n_samples: int,
    bandwidth_hz: float,
    sample_rate_hz: float,
    t0_sec: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """[FORMÜL] FM sinyali: exp(j * 2*pi * f_dev * integral(m(t) dt))."""
    t = t0_sec + np.arange(n_samples, dtype=np.float64) / sample_rate_hz
    f_mod = max(200.0, bandwidth_hz * 0.08)
    f_dev = bandwidth_hz * 0.35
    phase_offset = float(rng.uniform(0, 2 * np.pi))
    phase = (f_dev / f_mod) * np.sin(2.0 * np.pi * f_mod * t + phase_offset)
    return np.exp(1j * phase).astype(np.complex64)


def _generate_wideband_noise(
    n_samples: int,
    bandwidth_hz: float,
    sample_rate_hz: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Belirli bant genişliğine frekans uzayında (FFT) sınırlandırılmış geniş bant gürültü jammer'ı."""
    white = generate_awgn(n_samples, power=1.0, rng=rng)
    spectrum = np.fft.fft(white)
    freqs = np.fft.fftfreq(n_samples, d=1.0 / sample_rate_hz)
    mask = np.abs(freqs) <= (bandwidth_hz / 2.0)
    filtered = np.fft.ifft(spectrum * mask)
    return filtered.astype(np.complex64)


def _generate_sweep(
    n_samples: int,
    bandwidth_hz: float,
    sample_rate_hz: float,
    t0_sec: float,
    sweep_period_sec: float = 0.5,
) -> np.ndarray:
    """[FORMÜL] Doğrusal frekans tarayan (chirp / sweep) jammer:
    Anlık frekans f(t) = -BW/2 + BW * ((t mod T) / T), faz = 2*pi * integral(f(t) dt).
    """
    t = t0_sec + np.arange(n_samples, dtype=np.float64) / sample_rate_hz
    u = np.mod(t, sweep_period_sec)
    f_start = -bandwidth_hz / 2.0
    slope = bandwidth_hz / sweep_period_sec
    phase = 2.0 * np.pi * (f_start * u + 0.5 * slope * (u**2))
    return np.exp(1j * phase).astype(np.complex64)


def synthesize_signal(
    spec: SignalSpec,
    n_samples: int,
    sample_rate_hz: float,
    noise_floor_power: float,
    t0_sec: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Tek bir sinyal tanımı için SNR ölçekli ve frekans kaydırılmış IQ dizisi üretir."""
    if spec.kind in {"bpsk", "qpsk", "16qam"}:
        bb = _generate_psk_or_qam(spec.kind, n_samples, spec.bandwidth_hz, sample_rate_hz, rng)
    elif spec.kind == "fm":
        bb = _generate_fm(n_samples, spec.bandwidth_hz, sample_rate_hz, t0_sec, rng)
    elif spec.kind == "wideband_noise":
        bb = _generate_wideband_noise(n_samples, spec.bandwidth_hz, sample_rate_hz, rng)
    elif spec.kind == "sweep":
        bb = _generate_sweep(n_samples, spec.bandwidth_hz, sample_rate_hz, t0_sec)
    else:  # pragma: no cover
        raise ValueError(f"Desteklenmeyen sinyal turu: {spec.kind}")

    # [FORMÜL] Hedef sinyal gücü: P_sig = P_noise * 10^(SNR_dB / 10)
    target_power = noise_floor_power * (10.0 ** (spec.snr_db / 10.0))
    scaled = _normalize_to_power(bb, target_power)
    return _freq_shift(scaled, spec.freq_offset_hz, sample_rate_hz, t0_sec)


def synthesize_chunk(
    sensor: SensorScenario,
    start_sample: int,
    n_samples: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """Bir sensör için `[start_sample, start_sample + n_samples)` penceresindeki toplam IQ verisi."""
    fs = sensor.sample_rate_hz
    chunk_t0 = start_sample / fs
    chunk_t1 = (start_sample + n_samples) / fs

    iq = generate_awgn(n_samples, power=sensor.noise_floor_power, rng=rng)

    for sig in sensor.signals:
        overlap_start = max(chunk_t0, sig.start_sec)
        overlap_end = min(chunk_t1, sig.end_sec)
        if overlap_end <= overlap_start:
            continue

        idx_start = max(0, int(round((overlap_start - chunk_t0) * fs)))
        idx_end = min(n_samples, int(round((overlap_end - chunk_t0) * fs)))
        seg_len = idx_end - idx_start
        if seg_len <= 0:
            continue

        seg_t0 = chunk_t0 + (idx_start / fs)
        seg_iq = synthesize_signal(
            spec=sig,
            n_samples=seg_len,
            sample_rate_hz=fs,
            noise_floor_power=sensor.noise_floor_power,
            t0_sec=seg_t0,
            rng=rng,
        )
        iq[idx_start:idx_end] += seg_iq

    return iq.astype(np.complex64)
