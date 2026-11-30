"""Faz 4 — Sentetik Spektrogram YOLO Veri Seti Üreticisi (FR-A06, NFR-04).

[NEDEN] Doğrudan `signal-sim` dalga biçimi formüllerini ve `dsp-svc` STFT + Inferno LUT
motorunu kullanarak eğitim ve üretim görüntüleri arasında sıfır kayma (train/serve parity)
sağlıyoruz. Veri seti düşük/orta/yüksek SNR seviyelerine göre dengeli üretilir.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import numpy as np
import yaml

from dsp_svc.config import StftConfig
from dsp_svc.stft import iq_bytes_to_spectrogram_png
from signal_sim.scenario import SensorScenario, SignalSpec
from signal_sim.waveforms import generate_awgn, synthesize_signal

CLASS_NAMES = ("signal", "wideband_noise", "sweep", "burst")
CLASS_TO_ID = {name: idx for idx, name in enumerate(CLASS_NAMES)}

SNR_BUCKETS: dict[str, tuple[float, float]] = {
    "low_0_5db": (0.0, 5.0),
    "mid_6_12db": (6.0, 12.0),
    "high_13_20db": (13.0, 20.0),
}


@dataclass(frozen=True)
class YoloBox:
    class_id: int
    x_center: float
    y_center: float
    width: float
    height: float

    def to_yolo_line(self) -> str:
        return (
            f"{self.class_id} "
            f"{self.x_center:.6f} {self.y_center:.6f} "
            f"{self.width:.6f} {self.height:.6f}"
        )


def time_freq_to_yolo_box(
    class_id: int,
    t_start: float,
    t_end: float,
    duration_sec: float,
    freq_offset_hz: float,
    bandwidth_hz: float,
    sample_rate_hz: float,
) -> YoloBox:
    """[FORMÜL] Gerçek zaman (sn) ve frekans (Hz) aralığını YOLO normalize [0, 1] kutusuna çevirir.

    [DİKKAT] Yatay eksen `fftshift` ile [-fs/2, +fs/2] aralığındadır:
      x = 0.5 + (freq_offset / fs)
    Dikey eksen yukarıdan aşağıya [0, duration_sec] zaman akışıdır:
      y = t / duration_sec
    """
    x1 = float(np.clip(0.5 + (freq_offset_hz - bandwidth_hz / 2.0) / sample_rate_hz, 0.0, 1.0))
    x2 = float(np.clip(0.5 + (freq_offset_hz + bandwidth_hz / 2.0) / sample_rate_hz, 0.0, 1.0))
    y1 = float(np.clip(t_start / duration_sec, 0.0, 1.0))
    y2 = float(np.clip(t_end / duration_sec, 0.0, 1.0))

    w = max(1e-4, x2 - x1)
    h = max(1e-4, y2 - y1)
    return YoloBox(
        class_id=class_id,
        x_center=x1 + w / 2.0,
        y_center=y1 + h / 2.0,
        width=w,
        height=h,
    )


def _generate_fast_sweep(
    n_samples: int,
    bandwidth_hz: float,
    sample_rate_hz: float,
    freq_offset_hz: float,
    snr_db: float,
    noise_floor: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Tek bir 262 ms blok içinde çapraz tarama izi net görünsün diye hızlı chirp üretir."""
    t = np.arange(n_samples, dtype=np.float64) / sample_rate_hz
    sweep_period = float(rng.uniform(0.06, 0.14))
    u = np.mod(t, sweep_period)
    f_start = -bandwidth_hz / 2.0
    slope = bandwidth_hz / sweep_period
    phase = 2.0 * np.pi * (f_start * u + 0.5 * slope * (u**2))
    sig = np.exp(1j * phase)
    target_power = noise_floor * (10.0 ** (snr_db / 10.0))
    sig = sig * np.sqrt(target_power)
    carrier = np.exp(1j * 2.0 * np.pi * freq_offset_hz * t)
    return (sig * carrier).astype(np.complex64)


def _sample_non_overlapping_events(
    rng: np.random.Generator,
    duration_sec: float,
    sample_rate_hz: float,
    snr_range: tuple[float, float],
    max_events: int = 3,
) -> list[tuple[int, SignalSpec]]:
    """Tek bir spektrogram karesi için 1..max_events adet frekansta ayrışık olay seçer."""
    n_events = int(rng.integers(1, max_events + 1))
    chosen: list[tuple[int, SignalSpec]] = []
    occupied_freq: list[tuple[float, float]] = []

    for _ in range(n_events * 6):
        if len(chosen) >= n_events:
            break
        cls_name = str(rng.choice(CLASS_NAMES))
        cls_id = CLASS_TO_ID[cls_name]
        snr_db = float(rng.uniform(snr_range[0], snr_range[1]))

        if cls_name == "signal":
            kind = str(rng.choice(["bpsk", "qpsk", "16qam", "fm"]))
            bw = float(rng.uniform(14_000.0, 32_000.0))
            dur = float(rng.uniform(0.45, 0.95)) * duration_sec
        elif cls_name == "wideband_noise":
            kind = "wideband_noise"
            bw = float(rng.uniform(55_000.0, 95_000.0))
            dur = float(rng.uniform(0.45, 0.95)) * duration_sec
        elif cls_name == "sweep":
            kind = "sweep"
            bw = float(rng.uniform(50_000.0, 90_000.0))
            dur = float(rng.uniform(0.50, 0.95)) * duration_sec
        else:  # burst
            kind = str(rng.choice(["bpsk", "qpsk", "fm"]))
            bw = float(rng.uniform(14_000.0, 30_000.0))
            dur = float(rng.uniform(0.14, 0.28)) * duration_sec

        max_offset = (sample_rate_hz * 0.45) - (bw / 2.0)
        if max_offset <= 5_000.0:
            continue
        f_off = float(rng.uniform(-max_offset, max_offset))
        f_lo, f_hi = f_off - bw / 2.0, f_off + bw / 2.0

        # Etiket belirsizliğini önlemek için aynı karede frekans çakışmasını sınırla
        if any(not (f_hi + 8_000.0 < o_lo or f_lo - 8_000.0 > o_hi) for o_lo, o_hi in occupied_freq):
            continue

        t_start = float(rng.uniform(0.0, max(1e-4, duration_sec - dur)))
        t_end = min(duration_sec, t_start + dur)
        occupied_freq.append((f_lo, f_hi))

        spec = SignalSpec(
            kind=kind,
            label=cls_name,
            modulation=kind.upper() if cls_name in {"signal", "burst"} else None,
            start_sec=t_start,
            end_sec=t_end,
            freq_offset_hz=f_off,
            bandwidth_hz=bw,
            snr_db=snr_db,
        )
        chosen.append((cls_id, spec))

    return chosen


def generate_single_sample(
    rng: np.random.Generator,
    stft_cfg: StftConfig,
    snr_range: tuple[float, float],
    block_samples: int = 65_536,
    sample_rate_hz: float = 250_000.0,
    noise_floor: float = 1e-3,
) -> tuple[bytes, list[YoloBox]]:
    duration_sec = block_samples / sample_rate_hz
    iq = generate_awgn(block_samples, power=noise_floor, rng=rng)
    events = _sample_non_overlapping_events(rng, duration_sec, sample_rate_hz, snr_range)

    boxes: list[YoloBox] = []
    for cls_id, spec in events:
        i0 = max(0, int(round(spec.start_sec * sample_rate_hz)))
        i1 = min(block_samples, int(round(spec.end_sec * sample_rate_hz)))
        seg_len = i1 - i0
        if seg_len < 64:
            continue

        if spec.label == "sweep":
            seg = _generate_fast_sweep(
                seg_len, spec.bandwidth_hz, sample_rate_hz, spec.freq_offset_hz,
                spec.snr_db, noise_floor, rng,
            )
        else:
            seg = synthesize_signal(
                spec=spec,
                n_samples=seg_len,
                sample_rate_hz=sample_rate_hz,
                noise_floor_power=noise_floor,
                t0_sec=spec.start_sec,
                rng=rng,
            )
        iq[i0:i1] += seg
        boxes.append(
            time_freq_to_yolo_box(
                class_id=cls_id,
                t_start=spec.start_sec,
                t_end=spec.end_sec,
                duration_sec=duration_sec,
                freq_offset_hz=spec.freq_offset_hz,
                bandwidth_hz=spec.bandwidth_hz,
                sample_rate_hz=sample_rate_hz,
            )
        )

    raw_bytes = np.ascontiguousarray(iq, dtype="<c8").tobytes()
    png_bytes, _ = iq_bytes_to_spectrogram_png(raw_bytes, stft_cfg)
    return png_bytes, boxes


def generate_dataset(
    output_dir: Path,
    n_train: int = 240,
    n_val: int = 60,
    n_test: int = 60,
    seed: int = 42,
) -> Path:
    rng = np.random.default_rng(seed)
    stft_cfg = StftConfig(
        fft_size=1024,
        hop_size=256,
        window="hann",
        db_min=-45.0,
        db_max=5.0,
        image_width=512,
        image_height=256,
    )
    bucket_names = list(SNR_BUCKETS.keys())
    splits = {"train": n_train, "val": n_val, "test": n_test}

    meta_rows: list[dict] = []
    for split, count in splits.items():
        img_dir = output_dir / "images" / split
        lbl_dir = output_dir / "labels" / split
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        for idx in range(count):
            # [NEDEN] SNR kovalarını döngüsel seçerek her split içinde eşit SNR dengesi sağlıyoruz.
            bucket_name = bucket_names[idx % len(bucket_names)]
            snr_range = SNR_BUCKETS[bucket_name]
            png_bytes, boxes = generate_single_sample(rng, stft_cfg, snr_range)

            stem = f"{split}_{idx:04d}_{bucket_name}"
            img_path = img_dir / f"{stem}.png"
            lbl_path = lbl_dir / f"{stem}.txt"
            img_path.write_bytes(png_bytes)
            lbl_path.write_text("\n".join(b.to_yolo_line() for b in boxes) + "\n", encoding="utf-8")

            meta_rows.append(
                {
                    "split": split,
                    "stem": stem,
                    "snr_bucket": bucket_name,
                    "image": str(img_path),
                    "label": str(lbl_path),
                    "box_count": len(boxes),
                }
            )

    (output_dir / "metadata.jsonl").write_text(
        "\n".join(json.dumps(r) for r in meta_rows) + "\n", encoding="utf-8"
    )

    yaml_path = output_dir / "dataset.yaml"
    yaml_cfg = {
        "path": str(output_dir.resolve()),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {idx: name for idx, name in enumerate(CLASS_NAMES)},
    }
    yaml_path.write_text(yaml.safe_dump(yaml_cfg, sort_keys=False), encoding="utf-8")
    return yaml_path


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN YOLO sentetik spektrogram veri seti üreticisi")
    parser.add_argument("--out", default="ml/datasets/generated/yolo_v1", help="Çıktı klasörü")
    parser.add_argument("--train", type=int, default=240)
    parser.add_argument("--val", type=int, default=60)
    parser.add_argument("--test", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    yaml_path = generate_dataset(
        output_dir=Path(args.out),
        n_train=args.train,
        n_val=args.val,
        n_test=args.test,
        seed=args.seed,
    )
    print(f"OK: Veri seti olusturuldu -> {yaml_path} (train={args.train}, val={args.val}, test={args.test})")


if __name__ == "__main__":
    main()
