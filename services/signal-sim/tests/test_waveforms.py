"""Tüm 6 sinyal türü (FR-A03), AWGN güç ve frekans kaydırma doğrulama testleri."""

from __future__ import annotations

import numpy as np
import pytest

from signal_sim.scenario import SensorScenario, SignalSpec
from signal_sim.waveforms import generate_awgn, synthesize_chunk, synthesize_signal


def test_awgn_average_power_matches_target() -> None:
    rng = np.random.default_rng(123)
    target_power = 0.01
    noise = generate_awgn(100_000, power=target_power, rng=rng)
    assert noise.dtype == np.complex64
    measured_power = float(np.mean(np.abs(noise) ** 2))
    assert measured_power == pytest.approx(target_power, rel=0.05)


@pytest.mark.parametrize("kind", ["bpsk", "qpsk", "16qam", "fm", "wideband_noise", "sweep"])
def test_all_six_required_signal_kinds_match_length_and_snr_power(kind: str) -> None:
    """FR-A03: BPSK, QPSK, 16QAM, FM, wideband_noise ve sweep geçerli güçte üretilmeli."""
    rng = np.random.default_rng(7)
    noise_floor = 1e-3
    snr_db = 15.0
    spec = SignalSpec(
        kind=kind,
        label="signal" if kind not in {"wideband_noise", "sweep"} else kind,
        modulation=kind.upper() if kind not in {"wideband_noise", "sweep"} else None,
        start_sec=0.0,
        end_sec=1.0,
        freq_offset_hz=25_000.0,
        bandwidth_hz=20_000.0,
        snr_db=snr_db,
    )

    iq = synthesize_signal(
        spec=spec,
        n_samples=16_384,
        sample_rate_hz=250_000.0,
        noise_floor_power=noise_floor,
        t0_sec=0.0,
        rng=rng,
    )
    assert iq.shape == (16_384,)
    assert iq.dtype == np.complex64
    assert np.all(np.isfinite(iq))

    expected_power = noise_floor * (10.0 ** (snr_db / 10.0))
    measured_power = float(np.mean(np.abs(iq) ** 2))
    assert measured_power == pytest.approx(expected_power, rel=0.02)


def test_frequency_shift_places_energy_at_expected_offset() -> None:
    rng = np.random.default_rng(99)
    fs = 200_000.0
    f_offset = 40_000.0
    spec = SignalSpec(
        kind="bpsk",
        label="signal",
        modulation="BPSK",
        start_sec=0.0,
        end_sec=1.0,
        freq_offset_hz=f_offset,
        bandwidth_hz=5_000.0,
        snr_db=20.0,
    )
    iq = synthesize_signal(spec, n_samples=16_384, sample_rate_hz=fs, noise_floor_power=1e-3, t0_sec=0.0, rng=rng)
    freqs = np.fft.fftfreq(len(iq), d=1.0 / fs)
    mag = np.abs(np.fft.fft(iq))
    peak_freq = float(freqs[int(np.argmax(mag))])
    assert abs(peak_freq - f_offset) < 3_000.0


def test_synthesize_chunk_only_overlays_signal_inside_active_window() -> None:
    rng = np.random.default_rng(11)
    sensor = SensorScenario(
        sensor_id="S1",
        center_freq_hz=433e6,
        sample_rate_hz=10_000.0,
        noise_floor_power=1e-3,
        signals=(
            SignalSpec(
                kind="qpsk",
                label="signal",
                modulation="QPSK",
                start_sec=0.5,
                end_sec=1.0,
                freq_offset_hz=1_000.0,
                bandwidth_hz=1_000.0,
                snr_db=20.0,
            ),
        ),
    )

    # [0.0, 0.4] sn: sinyal yok, sadece gürültü tabanı (~1e-3)
    quiet = synthesize_chunk(sensor, start_sample=0, n_samples=4_000, rng=rng)
    # [0.5, 0.9] sn: +20 dB SNR sinyal var, güç ~100x artmalı
    active = synthesize_chunk(sensor, start_sample=5_000, n_samples=4_000, rng=rng)

    assert float(np.mean(np.abs(active) ** 2)) > 50.0 * float(np.mean(np.abs(quiet) ** 2))
