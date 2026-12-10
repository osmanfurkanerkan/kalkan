"""netsim-svc çok-sekmeli ağ simülatörü ve API birim testleri."""

from __future__ import annotations

from fastapi.testclient import TestClient

from netsim_svc.app import app
from netsim_svc.simulator import SimLink, SimRelay, simulate_network


def test_clean_multihop_network_high_kpi() -> None:
    relays = [
        SimRelay("R1", "Tepe-Kuzey-1", 39.985, 32.855),
        SimRelay("R2", "Tepe-Dogu-2", 39.955, 32.945),
    ]
    links = [
        SimLink("u1", "CMD-01", True, "R1", 26.0),
        SimLink("u2", "VEH-01", True, "R1", 22.0),
        SimLink("u3", "INF-01", True, "R2", 24.0),  # R2 -> R1 -> CMD-01 (3 sekme)
    ]
    res = simulate_network(relays, links)
    assert res["connectedUnits"] == 3
    assert res["connectedRatio"] == 1.0
    assert res["avgHops"] > 1.0
    assert res["packetLossPct"] < 1.0
    assert res["score"] > 70.0


def test_jammed_low_sinr_increases_latency_and_packet_loss() -> None:
    relays = [SimRelay("R1", "Tepe-Merkez-5", 39.940, 32.885)]
    clean_links = [
        SimLink("u1", "CMD-01", True, "R1", 25.0),
        SimLink("u2", "INF-01", True, "R1", 24.0),
    ]
    degraded_links = [
        SimLink("u1", "CMD-01", True, "R1", 7.0),
        SimLink("u2", "INF-01", True, "R1", 6.2),
    ]
    clean = simulate_network(relays, clean_links)
    degraded = simulate_network(relays, degraded_links)
    assert degraded["avgLatencyMs"] > clean["avgLatencyMs"]
    assert degraded["packetLossPct"] > clean["packetLossPct"]
    assert degraded["score"] < clean["score"]


def test_empty_relays_returns_zero_connectivity() -> None:
    res = simulate_network([], [SimLink("u1", "CMD-01", False, None, -20.0)])
    assert res["connectedRatio"] == 0.0
    assert res["packetLossPct"] == 100.0
    assert res["score"] == 0.0


def test_fastapi_simulate_endpoint() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    resp = client.post(
        "/api/netsim/simulate",
        json={
            "selectedRelays": [{"siteId": "R1", "name": "Tepe-1", "lat": 39.94, "lon": 32.88}],
            "links": [
                {"unitId": "u1", "callsign": "CMD-01", "connected": True, "bestRelaySiteId": "R1", "sinrDb": 20.0},
                {"unitId": "u2", "callsign": "INF-01", "connected": True, "bestRelaySiteId": "R1", "sinrDb": 18.0},
                {"unitId": "u3", "callsign": "INF-02", "connected": False, "bestRelaySiteId": None, "sinrDb": -5.0},
            ],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["connectedUnits"] == 2
    assert body["totalUnits"] == 3
    assert body["relayCount"] == 1
