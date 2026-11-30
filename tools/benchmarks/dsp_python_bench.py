"""Faz 3 DSP Python Taban Ölçümü (Baseline) — Faz 7 Rust NFR-03 (>= 3x) kıyaslaması için.

200 adet 65.536 örnekli (512 KiB = toplam 100 MB) karmaşık IQ bloğu üzerinde
saf STFT + dB + Inferno PNG üretim hızını (blok/sn, p50/p95/p99 ms) ölçer.
"""

from __future__ import annotations

import json
import resource
import time
import numpy as np

from dsp_svc.config import StftConfig
from dsp_svc.stft import iq_bytes_to_spectrogram_png

BLOCKS = 200
SAMPLES_PER_BLOCK = 65_536


def main() -> None:
    rng = np.random.default_rng(42)
    # Gerçekçi 1 blok üret: gürültü + QPSK/ton + wideband enerji
    t = np.arange(SAMPLES_PER_BLOCK, dtype=np.float64) / 250_000.0
    iq = (
        (rng.normal(0, 0.022, SAMPLES_PER_BLOCK) + 1j * rng.normal(0, 0.022, SAMPLES_PER_BLOCK))
        + 0.15 * np.exp(1j * 2.0 * np.pi * 45_000.0 * t)
    ).astype("<c8")
    raw_block = iq.tobytes()

    cfg = StftConfig(
        fft_size=1024,
        hop_size=256,
        window="hann",
        db_min=-45.0,
        db_max=5.0,
        image_width=512,
        image_height=256,
    )

    # Isınma (warmup)
    png_sample, _ = iq_bytes_to_spectrogram_png(raw_block, cfg)

    durations_ms: list[float] = []
    t_total_start = time.perf_counter()
    for _ in range(BLOCKS):
        t0 = time.perf_counter()
        iq_bytes_to_spectrogram_png(raw_block, cfg)
        durations_ms.append((time.perf_counter() - t0) * 1000.0)
    total_sec = time.perf_counter() - t_total_start

    arr = np.array(durations_ms)
    # Linux'ta ru_maxrss KiB cinsindendir
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    result = {
        "blocks": BLOCKS,
        "samples_per_block": SAMPLES_PER_BLOCK,
        "total_input_mb": round((BLOCKS * len(raw_block)) / (1024 * 1024), 1),
        "png_size_kb": round(len(png_sample) / 1024.0, 1),
        "total_sec": round(total_sec, 3),
        "throughput_blocks_per_sec": round(BLOCKS / total_sec, 2),
        "mean_ms": round(float(np.mean(arr)), 2),
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "p99_ms": round(float(np.percentile(arr, 99)), 2),
        "peak_rss_mb": round(peak_rss_mb, 1),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
