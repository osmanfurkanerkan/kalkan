"""Faz 9 — 3 Ankara Taktik Senaryosunda Random vs Greedy vs Genetik Algoritma Benchmark'ı.

Canlı propagation-svc (:8006) + optimizer-svc (:8007) üzerinden çalışır ve karşılaştırma tablosu üretir.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from typing import Any

import httpx

# 6 temel scenario_db tepesi + 6 ikincil Ankara taktik tepe (toplam 12 aday nokta)
CANDIDATE_SITES: list[dict[str, Any]] = [
    {"siteId": "S-KUZEY-1", "name": "Tepe-Kuzey-1", "lat": 39.985, "lon": 32.855, "elevationM": 1180.0, "mastHeightM": 20.0},
    {"siteId": "S-DOGU-2", "name": "Tepe-Dogu-2", "lat": 39.955, "lon": 32.945, "elevationM": 1240.0, "mastHeightM": 18.0},
    {"siteId": "S-GUNEY-3", "name": "Tepe-Guney-3", "lat": 39.885, "lon": 32.885, "elevationM": 1150.0, "mastHeightM": 15.0},
    {"siteId": "S-BATI-4", "name": "Tepe-Bati-4", "lat": 39.935, "lon": 32.805, "elevationM": 1120.0, "mastHeightM": 15.0},
    {"siteId": "S-MERKEZ-5", "name": "Tepe-Merkez-5", "lat": 39.940, "lon": 32.885, "elevationM": 1060.0, "mastHeightM": 25.0},
    {"siteId": "S-KD-6", "name": "Tepe-KD-6", "lat": 39.980, "lon": 32.925, "elevationM": 1290.0, "mastHeightM": 20.0},
    {"siteId": "S-KB-7", "name": "Tepe-KB-7", "lat": 39.988, "lon": 32.805, "elevationM": 1105.0, "mastHeightM": 15.0},
    {"siteId": "S-GB-8", "name": "Tepe-GB-8", "lat": 39.892, "lon": 32.815, "elevationM": 1090.0, "mastHeightM": 15.0},
    {"siteId": "S-GD-9", "name": "Tepe-GD-9", "lat": 39.895, "lon": 32.950, "elevationM": 1170.0, "mastHeightM": 18.0},
    {"siteId": "S-VADIK-10", "name": "Sirt-Kuzey-10", "lat": 39.958, "lon": 32.860, "elevationM": 1150.0, "mastHeightM": 12.0},
    {"siteId": "S-VADIG-11", "name": "Sirt-GD-11", "lat": 39.915, "lon": 32.915, "elevationM": 1165.0, "mastHeightM": 12.0},
    {"siteId": "S-OVAM-12", "name": "Ova-Merkez-12", "lat": 39.925, "lon": 32.860, "elevationM": 890.0, "mastHeightM": 10.0},
]


def _generate_units(count: int, seed: int, clustered: bool = False) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    units: list[dict[str, Any]] = []
    if not clustered:
        for i in range(1, count + 1):
            units.append(
                {
                    "unitId": f"U-{i:02d}",
                    "callsign": f"UNIT-{i:02d}",
                    "lat": round(rng.uniform(39.882, 39.998), 6),
                    "lon": round(rng.uniform(32.792, 32.968), 6),
                }
            )
    else:
        # 4 ayrı vadi/sektör kümesine dağılmış zorlu birlik yerleşimi
        centers = [(39.985, 32.820), (39.972, 32.945), (39.895, 32.830), (39.900, 32.945)]
        for i in range(1, count + 1):
            c_lat, c_lon = centers[i % len(centers)]
            units.append(
                {
                    "unitId": f"U-{i:02d}",
                    "callsign": f"UNIT-{i:02d}",
                    "lat": round(c_lat + rng.uniform(-0.018, 0.018), 6),
                    "lon": round(c_lon + rng.uniform(-0.022, 0.022), 6),
                }
            )
    return units


def build_scenarios() -> list[dict[str, Any]]:
    # [NEDEN] scenario_db içindeki UHF-RELAY-HIGH profiline uyumlu araç rölesi (36 dBm, 6 dBi)
    #         ve kırsal/engebeli Ankara arazi kaybı (n=2.85) kullanarak hem görüş hattının hem
    #         de jammer karşısında akıllı tepe seçiminin gerçekçi farkını ölçüyoruz.
    tactical_radio = {
        "freqMhz": 433.0,
        "txPowerDbm": 36.0,
        "txGainDbi": 6.0,
        "rxGainDbi": 2.0,
        "rxSensitivityDbm": -98.0,
        "sinrThresholdDb": 6.0,
        "pathLossExp": 2.85,
    }
    return [
        {
            "name": "S1: Temiz Ankara (Jammer Yok, K<=3)",
            "maxRelays": 3,
            "units": _generate_units(50, seed=42, clustered=False),
            "jammingZones": [],
            "radio": tactical_radio,
        },
        {
            "name": "S2: Merkez Jammer (42 dBm, K<=3)",
            "maxRelays": 3,
            "units": _generate_units(50, seed=42, clustered=False),
            "jammingZones": [
                {"jammerId": "J-MERKEZ", "lat": 39.9334, "lon": 32.8597, "severity": 0.85, "txPowerDbm": 42.0}
            ],
            "radio": tactical_radio,
        },
        {
            "name": "S3: Cift Jammer + 4 Dagilmis Kume (K<=4)",
            "maxRelays": 4,
            "units": _generate_units(50, seed=99, clustered=True),
            "jammingZones": [
                {"jammerId": "J-KB", "lat": 39.970, "lon": 32.840, "severity": 0.85, "txPowerDbm": 41.0},
                {"jammerId": "J-GD", "lat": 39.910, "lon": 32.925, "severity": 0.85, "txPowerDbm": 41.0},
            ],
            "radio": tactical_radio,
        },
    ]


def run_benchmark(propagation_url: str, optimizer_url: str, random_trials: int = 20) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    client = httpx.Client(timeout=15.0)

    for sc in build_scenarios():
        mat_resp = client.post(
            f"{propagation_url}/api/propagation/matrix",
            json={
                "units": sc["units"],
                "relays": CANDIDATE_SITES,
                "jammingZones": sc["jammingZones"],
                "radio": sc["radio"],
            },
        )
        mat_resp.raise_for_status()
        matrix = mat_resp.json()

        # Adil taban ölçüm: Random algoritmayı 20 farklı tohumla (seed) çalıştırıp ortalamasını al
        rand_runs = []
        for s in range(1, random_trials + 1):
            r = client.post(
                f"{optimizer_url}/api/optimize",
                json={
                    "algorithm": "random",
                    "maxRelays": sc["maxRelays"],
                    "seed": s,
                    "coverageMatrix": matrix,
                },
            )
            r.raise_for_status()
            rand_runs.append(r.json())

        rand_avg = {
            "scenario": sc["name"],
            "algorithm": f"random ({random_trials}-deneme ort.)",
            "connectedRatio": round(statistics.mean(x["connectedRatio"] for x in rand_runs), 4),
            "relayCount": round(statistics.mean(x["relayCount"] for x in rand_runs), 2),
            "avgSinrDb": round(statistics.mean(x["avgSinrDb"] for x in rand_runs), 2),
            "score": round(statistics.mean(x["score"] for x in rand_runs), 2),
            "elapsedMs": round(statistics.mean(x["elapsedMs"] for x in rand_runs), 3),
            "selectedSiteIds": rand_runs[0]["selectedSiteIds"],
        }
        rows.append(rand_avg)

        for algo in ("greedy", "ga", "ppo"):
            r = client.post(
                f"{optimizer_url}/api/optimize",
                json={
                    "algorithm": algo,
                    "maxRelays": sc["maxRelays"],
                    "seed": 42,
                    "coverageMatrix": matrix,
                },
            )
            r.raise_for_status()
            body = r.json()
            rows.append(
                {
                    "scenario": sc["name"],
                    "algorithm": algo,
                    "connectedRatio": body["connectedRatio"],
                    "relayCount": body["relayCount"],
                    "avgSinrDb": body["avgSinrDb"],
                    "score": body["score"],
                    "elapsedMs": body["elapsedMs"],
                    "selectedSiteIds": body["selectedSiteIds"],
                }
            )

    # S4: Klasik Greedy Set Cover Tuzağı (18 birim, 8 tepe, K<=2 — Greedy yerel optimumda kalır!)
    trap_conn = [[False] * 18 for _ in range(8)]
    for u in range(10):
        trap_conn[0][u] = True  # Tuzak tepe: tek başına en büyük (10/18) ama tamamlayıcısı yok
    for u in list(range(0, 5)) + list(range(10, 14)):
        trap_conn[1][u] = True  # Optimal ikili parça A (9/18)
    for u in list(range(5, 10)) + list(range(14, 18)):
        trap_conn[2][u] = True  # Optimal ikili parça B (9/18) -> S1+S2 = 18/18 (%100)!
    for s_idx, cols in [(3, [0, 1, 2, 10]), (4, [5, 6, 7, 14]), (5, [2, 3, 8, 9]), (6, [11, 12, 15]), (7, [4, 13, 16])]:
        for u in cols:
            trap_conn[s_idx][u] = True
    trap_matrix = {
        "siteIds": [f"TRAP-S{i}" for i in range(8)],
        "unitIds": [f"U-{u:02d}" for u in range(18)],
        "sinrMatrixDb": [[20.0 if c else -12.0 for c in row] for row in trap_conn],
        "connectedMatrix": trap_conn,
    }
    for algo in ("random", "greedy", "ga", "ppo"):
        r = client.post(
            f"{optimizer_url}/api/optimize",
            json={"algorithm": algo, "maxRelays": 2, "seed": 42, "coverageMatrix": trap_matrix},
        )
        r.raise_for_status()
        body = r.json()
        rows.append(
            {
                "scenario": "S4: Set Cover Tuzagi (18 Birim, K<=2)",
                "algorithm": algo,
                "connectedRatio": body["connectedRatio"],
                "relayCount": body["relayCount"],
                "avgSinrDb": body["avgSinrDb"],
                "score": body["score"],
                "elapsedMs": body["elapsedMs"],
                "selectedSiteIds": body["selectedSiteIds"],
            }
        )

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Faz 9 — 3 senaryo x 3 algoritma benchmark")
    parser.add_argument("--propagation-url", default="http://localhost:8006")
    parser.add_argument("--optimizer-url", default="http://localhost:8007")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rows = run_benchmark(args.propagation_url, args.optimizer_url)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return

    print("| Senaryo | Algoritma | Bağlı Oran | Röle | Ort. SINR (dB) | Skor | Süre (ms) | Seçilen Tepeler |")
    print("|---|---|---:|---:|---:|---:|---:|---|")
    for r in rows:
        pct = f"{r['connectedRatio'] * 100:.1f}%"
        sites = ", ".join(r["selectedSiteIds"])
        print(
            f"| {r['scenario']} | {r['algorithm']} | {pct} | {r['relayCount']} | "
            f"{r['avgSinrDb']:.2f} | {r['score']:.2f} | {r['elapsedMs']:.3f} | {sites} |"
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(f"Benchmark error: {err}", file=sys.stderr)
        sys.exit(1)
