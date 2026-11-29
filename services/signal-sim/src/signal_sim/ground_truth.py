"""Ground truth (doğru cevap) etiket kayıtçısı (FR-A02).

[NEDEN] Simülatörün ürettiği her sinyal ve jammer'ın kesin UTC zamanı ile Hz frekans
aralığı JSONL formatında saklanır; Faz 4'te YOLO eğitimi ve Faz 5'te jamming
doğruluk ölçümü bu cevap anahtarına göre yapılır.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from signal_sim.scenario import ScenarioConfig


def build_ground_truth_records(
    scenario: ScenarioConfig,
    session_ids: dict[str, str],
    base_start_ts: datetime,
) -> list[dict]:
    utc_start = (
        base_start_ts
        if base_start_ts.tzinfo is not None
        else base_start_ts.replace(tzinfo=timezone.utc)
    )
    records: list[dict] = []
    for sensor in scenario.sensors:
        session_id = session_ids[sensor.sensor_id]
        for sig in sensor.signals:
            t_start = utc_start + timedelta(seconds=sig.start_sec)
            t_end = utc_start + timedelta(seconds=sig.end_sec)
            f_center = sensor.center_freq_hz + sig.freq_offset_hz
            f_low = f_center - (sig.bandwidth_hz / 2.0)
            f_high = f_center + (sig.bandwidth_hz / 2.0)
            records.append(
                {
                    "scenario": scenario.name,
                    "sensor_id": sensor.sensor_id,
                    "session_id": session_id,
                    "kind": sig.kind,
                    "label": sig.label,
                    "modulation": sig.modulation,
                    "t_start_utc": t_start.isoformat(),
                    "t_end_utc": t_end.isoformat(),
                    "f_low_hz": f_low,
                    "f_high_hz": f_high,
                    "snr_db": sig.snr_db,
                }
            )
    return records


def write_ground_truth_jsonl(records: list[dict], output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return path
