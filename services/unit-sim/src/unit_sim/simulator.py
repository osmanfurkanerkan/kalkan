"""Ankara taktik sektörü içinde hareket eden sentetik birim simülatörü."""

from __future__ import annotations

import math
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

# [NEDEN] Ankara taktik sektörü sınırları scenario_db V1 terrain_area poligonuyla birebir uyumludur.
MIN_LAT, MAX_LAT = 39.880, 40.000
MIN_LON, MAX_LON = 32.790, 32.970
METERS_PER_DEG_LAT = 111_320.0

DEFAULT_SCENARIO_ID = "10000000-0000-0000-0000-000000000001"
UNIT_NAMESPACE = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")


@dataclass
class TacticalUnit:
    unit_id: str
    callsign: str
    unit_type: str
    lat: float
    lon: float
    altitude_m: float
    speed_mps: float
    heading_rad: float

    def step(self, dt_sec: float, rng: random.Random) -> None:
        """[FORMÜL] Birimi hızı ve yönü doğrultusunda dt_sec kadar ilerletir;
        sektör sınırına yaklaşırsa yumuşak yön değişikliği yapar.
        """
        # Küçük doğal yön sapması (±6 derece)
        self.heading_rad += rng.uniform(-0.10, 0.10)
        dist_m = self.speed_mps * dt_sec

        d_lat = (dist_m * math.cos(self.heading_rad)) / METERS_PER_DEG_LAT
        meters_per_deg_lon = METERS_PER_DEG_LAT * math.cos(math.radians(self.lat))
        d_lon = (dist_m * math.sin(self.heading_rad)) / meters_per_deg_lon

        next_lat = self.lat + d_lat
        next_lon = self.lon + d_lon

        if next_lat < MIN_LAT or next_lat > MAX_LAT:
            self.heading_rad = math.pi - self.heading_rad
            next_lat = max(MIN_LAT, min(MAX_LAT, next_lat))
        if next_lon < MIN_LON or next_lon > MAX_LON:
            self.heading_rad = -self.heading_rad
            next_lon = max(MIN_LON, min(MAX_LON, next_lon))

        self.lat = next_lat
        self.lon = next_lon

    def to_payload(self, scenario_id: str, recorded_at: datetime | None = None) -> dict[str, Any]:
        ts = recorded_at or datetime.now(timezone.utc)
        return {
            "scenarioId": scenario_id,
            "unitId": self.unit_id,
            "callsign": self.callsign,
            "unitType": self.unit_type,
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "altitudeM": round(self.altitude_m, 1),
            "speedMps": round(self.speed_mps, 2),
            "recordedAt": ts.isoformat().replace("+00:00", "Z"),
        }


def build_fleet(count: int = 50, seed: int = 42) -> list[TacticalUnit]:
    """[NEDEN] Deterministik tohum (seed) ile her çalıştırmada aynı 50 birim UUID ve çağrı
    kodlarını üretir; böylece senaryo testleri tekrarlanabilir olur.
    Dağılım (count=50 için): 2 command, 6 relay, 22 vehicle, 20 infantry.
    """
    rng = random.Random(seed)
    fleet: list[TacticalUnit] = []

    for idx in range(1, count + 1):
        if idx <= 2:
            unit_type = "command"
            callsign = f"CMD-{idx:02d}"
            speed = rng.uniform(0.5, 2.5)
            alt = rng.uniform(960.0, 1080.0)
        elif idx <= 8:
            unit_type = "relay"
            callsign = f"RLY-{idx - 2:02d}"
            speed = rng.uniform(4.0, 11.0)
            alt = rng.uniform(1020.0, 1220.0)
        elif idx <= 30:
            unit_type = "vehicle"
            callsign = f"VEH-{idx - 8:02d}"
            speed = rng.uniform(6.0, 18.0)
            alt = rng.uniform(860.0, 1020.0)
        else:
            unit_type = "infantry"
            callsign = f"INF-{idx - 30:02d}"
            speed = rng.uniform(1.0, 2.5)
            alt = rng.uniform(880.0, 1060.0)

        unit_uuid = str(uuid.uuid5(UNIT_NAMESPACE, callsign))
        fleet.append(
            TacticalUnit(
                unit_id=unit_uuid,
                callsign=callsign,
                unit_type=unit_type,
                lat=rng.uniform(MIN_LAT + 0.005, MAX_LAT - 0.005),
                lon=rng.uniform(MIN_LON + 0.005, MAX_LON - 0.005),
                altitude_m=alt,
                speed_mps=speed,
                heading_rad=rng.uniform(0.0, 2.0 * math.pi),
            )
        )
    return fleet
