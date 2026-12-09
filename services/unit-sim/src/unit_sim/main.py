"""unit-sim CLI giriş noktası: 50 hareketli birimin konumlarını Go telemetry-gateway'e gönderir."""

from __future__ import annotations

import argparse
import logging
import random
import time
from datetime import datetime, timezone

import requests

from unit_sim.simulator import DEFAULT_SCENARIO_ID, build_fleet

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("unit-sim")


def run_simulation(
    target_url: str,
    scenario_id: str,
    unit_count: int,
    ticks: int,
    interval_sec: float,
    seed: int = 42,
    continuous: bool = False,
) -> dict[str, int]:
    """Filoyu adım adım ilerletip HTTP JSON toplu istekleriyle gateway'e yollar."""
    fleet = build_fleet(count=unit_count, seed=seed)
    rng = random.Random(seed + 100)
    session = requests.Session()

    total_sent = 0
    total_accepted = 0
    total_rejected = 0
    tick = 0

    while continuous or tick < ticks:
        tick += 1
        now = datetime.now(timezone.utc)
        batch = []
        for unit in fleet:
            if tick > 1:
                unit.step(max(interval_sec, 1.0), rng)
            batch.append(unit.to_payload(scenario_id, recorded_at=now))

        resp = session.post(target_url, json=batch, timeout=5.0)
        resp.raise_for_status()
        body = resp.json()
        accepted = int(body.get("accepted", len(batch)))
        rejected = int(body.get("rejected", 0))

        total_sent += len(batch)
        total_accepted += accepted
        total_rejected += rejected
        log.info(
            "tick=%d sent=%d accepted=%d rejected=%d status=%d",
            tick,
            len(batch),
            accepted,
            rejected,
            resp.status_code,
        )

        if continuous or tick < ticks:
            if interval_sec > 0:
                time.sleep(interval_sec)

    return {
        "ticks": tick,
        "sent": total_sent,
        "accepted": total_accepted,
        "rejected": total_rejected,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN 50 hareketli birim telemetri simülatörü")
    parser.add_argument(
        "--target",
        default="http://localhost:8084/api/telemetry/positions",
        help="Go telemetry-gateway pozisyon uç noktası",
    )
    parser.add_argument("--scenario-id", default=DEFAULT_SCENARIO_ID)
    parser.add_argument("--units", type=int, default=50)
    parser.add_argument("--ticks", type=int, default=5)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--continuous", action="store_true")
    args = parser.parse_args()

    summary = run_simulation(
        target_url=args.target,
        scenario_id=args.scenario_id,
        unit_count=args.units,
        ticks=args.ticks,
        interval_sec=args.interval,
        seed=args.seed,
        continuous=args.continuous,
    )
    log.info("Simulation finished: %s", summary)


if __name__ == "__main__":
    main()
