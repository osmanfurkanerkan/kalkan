"""YAML senaryo yükleyici ve doğrulayıcı (FR-A01..FR-A03)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import yaml

SUPPORTED_SIGNAL_KINDS = frozenset(
    {"bpsk", "qpsk", "16qam", "fm", "wideband_noise", "sweep"}
)


@dataclass(frozen=True)
class SignalSpec:
    kind: str
    label: str
    modulation: str | None
    start_sec: float
    end_sec: float
    freq_offset_hz: float
    bandwidth_hz: float
    snr_db: float

    def validate(self, duration_sec: float, sample_rate_hz: float) -> None:
        if self.kind not in SUPPORTED_SIGNAL_KINDS:
            raise ValueError(f"Desteklenmeyen sinyal turu: {self.kind}")
        if self.start_sec < 0 or self.end_sec <= self.start_sec or self.end_sec > duration_sec:
            raise ValueError(
                f"Gecersiz sinyal zaman araligi: [{self.start_sec}, {self.end_sec}] (sure={duration_sec})"
            )
        if self.bandwidth_hz <= 0 or self.bandwidth_hz > sample_rate_hz:
            raise ValueError(f"Gecersiz bant genisligi: {self.bandwidth_hz}")
        # [FORMÜL] Karmaşık IQ örneklemesinde Nyquist sınırı [-fs/2, +fs/2] aralığıdır.
        nyquist = sample_rate_hz / 2.0
        if abs(self.freq_offset_hz) >= nyquist:
            raise ValueError(
                f"Frekans kaymasi Nyquist sinirini asiyor: {self.freq_offset_hz} Hz (sinir={nyquist} Hz)"
            )


@dataclass(frozen=True)
class SensorScenario:
    sensor_id: str
    center_freq_hz: float
    sample_rate_hz: float
    noise_floor_power: float
    signals: tuple[SignalSpec, ...]

    def validate(self, duration_sec: float) -> None:
        if not self.sensor_id:
            raise ValueError("sensor_id bos olamaz")
        if self.sample_rate_hz <= 0 or self.center_freq_hz <= 0:
            raise ValueError("Frekans ve ornekleme hizi pozitif olmalidir")
        if self.noise_floor_power <= 0:
            raise ValueError("noise_floor_power pozitif olmalidir")
        for sig in self.signals:
            sig.validate(duration_sec=duration_sec, sample_rate_hz=self.sample_rate_hz)


@dataclass(frozen=True)
class ScenarioConfig:
    name: str
    seed: int
    duration_sec: float
    chunk_samples: int
    sensors: tuple[SensorScenario, ...]

    def validate(self) -> None:
        if not self.name:
            raise ValueError("Senaryo adi bos olamaz")
        if self.duration_sec <= 0:
            raise ValueError("duration_sec pozitif olmalidir")
        if self.chunk_samples <= 0:
            raise ValueError("chunk_samples pozitif olmalidir")
        if not self.sensors:
            raise ValueError("En az bir sensor tanimlanmalidir")
        for sensor in self.sensors:
            sensor.validate(duration_sec=self.duration_sec)


def load_scenario(path: str | Path) -> ScenarioConfig:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    sensors: list[SensorScenario] = []
    for s in raw.get("sensors", []):
        signals = tuple(
            SignalSpec(
                kind=str(sig["kind"]).lower(),
                label=str(sig["label"]),
                modulation=sig.get("modulation"),
                start_sec=float(sig["start_sec"]),
                end_sec=float(sig["end_sec"]),
                freq_offset_hz=float(sig["freq_offset_hz"]),
                bandwidth_hz=float(sig["bandwidth_hz"]),
                snr_db=float(sig["snr_db"]),
            )
            for sig in s.get("signals", [])
        )
        sensors.append(
            SensorScenario(
                sensor_id=str(s["sensor_id"]),
                center_freq_hz=float(s["center_freq_hz"]),
                sample_rate_hz=float(s["sample_rate_hz"]),
                noise_floor_power=float(s.get("noise_floor_power", 1e-3)),
                signals=signals,
            )
        )

    cfg = ScenarioConfig(
        name=str(raw["name"]),
        seed=int(raw.get("seed", 42)),
        duration_sec=float(raw["duration_sec"]),
        chunk_samples=int(raw.get("chunk_samples", 32768)),
        sensors=tuple(sensors),
    )
    cfg.validate()
    return cfg
