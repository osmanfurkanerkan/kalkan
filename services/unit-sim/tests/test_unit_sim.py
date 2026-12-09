"""unit-sim birim testleri."""

from __future__ import annotations

import math
import random
from unittest.mock import MagicMock, patch

from unit_sim.main import run_simulation
from unit_sim.simulator import DEFAULT_SCENARIO_ID, MAX_LAT, MAX_LON, MIN_LAT, MIN_LON, build_fleet


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def test_build_fleet_50_deterministic_units() -> None:
    fleet_a = build_fleet(50, seed=42)
    fleet_b = build_fleet(50, seed=42)

    assert len(fleet_a) == 50
    assert [u.unit_id for u in fleet_a] == [u.unit_id for u in fleet_b]
    assert len({u.callsign for u in fleet_a}) == 50

    counts = {"command": 0, "relay": 0, "vehicle": 0, "infantry": 0}
    for u in fleet_a:
        counts[u.unit_type] += 1
        assert MIN_LAT <= u.lat <= MAX_LAT
        assert MIN_LON <= u.lon <= MAX_LON
    assert counts == {"command": 2, "relay": 6, "vehicle": 22, "infantry": 20}


def test_unit_step_stays_in_bounds_and_physical_speed() -> None:
    fleet = build_fleet(50, seed=7)
    rng = random.Random(99)

    for u in fleet:
        lat0, lon0 = u.lat, u.lon
        u.step(1.0, rng)
        assert MIN_LAT <= u.lat <= MAX_LAT
        assert MIN_LON <= u.lon <= MAX_LON
        dist_m = _haversine_m(lat0, lon0, u.lat, u.lon)
        # Go telemetry-gateway'deki 150 m/s fiziksel sıçrama eşiğinin çok altında kalmalı
        assert dist_m < 30.0


def test_run_simulation_posts_batches() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 202
    mock_resp.json.return_value = {"accepted": 10, "rejected": 0}
    mock_resp.raise_for_status.return_value = None

    with patch("unit_sim.main.requests.Session.post", return_value=mock_resp) as mock_post:
        summary = run_simulation(
            target_url="http://localhost:8084/api/telemetry/positions",
            scenario_id=DEFAULT_SCENARIO_ID,
            unit_count=10,
            ticks=3,
            interval_sec=0.0,
        )

    assert summary == {"ticks": 3, "sent": 30, "accepted": 30, "rejected": 0}
    assert mock_post.call_count == 3
