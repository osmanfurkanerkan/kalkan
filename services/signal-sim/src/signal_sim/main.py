"""signal-sim CLI giriş noktası."""

from __future__ import annotations

import argparse
import json
import os
import time

from signal_sim.grpc_client import run_scenario
from signal_sim.scenario import load_scenario


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN sentetik IQ simülatörü")
    parser.add_argument(
        "--scenario",
        default=os.getenv("SIM_SCENARIO_PATH", "/app/scenarios/faz1_demo.yaml"),
        help="YAML senaryo dosyası yolu",
    )
    parser.add_argument(
        "--target",
        default=os.getenv("INGEST_GRPC_TARGET", "localhost:50051"),
        help="sensor-ingest gRPC adresi (host:port)",
    )
    parser.add_argument(
        "--gt-output",
        default=os.getenv("SIM_GT_OUTPUT", "/tmp/ground_truth.jsonl"),
        help="Ground truth JSONL çıktı yolu",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="Veriyi gerçek zamanlı örnekleme hızıyla senkron gönder",
    )
    args = parser.parse_args()

    scenario = load_scenario(args.scenario)
    t0 = time.perf_counter()
    results, gt_path = run_scenario(
        scenario=scenario,
        target=args.target,
        gt_output=args.gt_output,
        realtime=args.realtime,
    )
    total_elapsed = time.perf_counter() - t0
    total_blocks = sum(r.blocks_stored for r in results)
    total_samples = sum(r.total_samples for r in results)

    summary = {
        "scenario": scenario.name,
        "sensors": len(results),
        "total_blocks_stored": total_blocks,
        "total_samples": total_samples,
        "total_elapsed_sec": round(total_elapsed, 3),
        "throughput_blocks_per_sec": round(total_blocks / max(total_elapsed, 1e-6), 2),
        "ground_truth_file": str(gt_path) if gt_path else None,
        "per_sensor": [
            {
                "sensor_id": r.sensor_id,
                "session_id": r.session_id,
                "blocks_stored": r.blocks_stored,
                "total_samples": r.total_samples,
                "elapsed_sec": round(r.elapsed_sec, 3),
            }
            for r in results
        ],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
