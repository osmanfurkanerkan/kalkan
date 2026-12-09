"""propagation-svc radyo fiziği, arazi kırınımı ve HTTP API birim testleri."""

from __future__ import annotations

from fastapi.testclient import TestClient

from propagation_svc.app import app
from propagation_svc.physics import (
    JammerNode,
    RadioConfig,
    RelayNode,
    UnitNode,
    evaluate_placement,
    fspl_log_distance_db,
    knife_edge_diffraction_db,
)
from propagation_svc.terrain import haversine_m, sample_elevation_m


def test_fspl_increases_monotonically_with_distance() -> None:
    loss_1km = fspl_log_distance_db(1000.0, 433.0)
    loss_5km = fspl_log_distance_db(5000.0, 433.0)
    loss_10km = fspl_log_distance_db(10000.0, 433.0)
    assert loss_1km < loss_5km < loss_10km
    assert 80.0 < loss_1km < 105.0


def test_knife_edge_loss_higher_when_obstructed_by_ridge() -> None:
    # Kuzey-merkez sırtı (39.958, 32.860) üzerinden geçen alçak yol vs yüksek tepe üstünden geçen yol
    low_loss = knife_edge_diffraction_db(
        tx_lat=39.940,
        tx_lon=32.860,
        tx_abs_alt_m=sample_elevation_m(39.940, 32.860) + 2.0,
        rx_lat=39.975,
        rx_lon=32.860,
        rx_abs_alt_m=sample_elevation_m(39.975, 32.860) + 2.0,
        freq_mhz=433.0,
    )
    high_los_loss = knife_edge_diffraction_db(
        tx_lat=39.940,
        tx_lon=32.860,
        tx_abs_alt_m=sample_elevation_m(39.940, 32.860) + 350.0,
        rx_lat=39.975,
        rx_lon=32.860,
        rx_abs_alt_m=sample_elevation_m(39.975, 32.860) + 350.0,
        freq_mhz=433.0,
    )
    assert low_loss > high_los_loss
    assert low_loss > 5.0
    assert high_los_loss == 0.0


def test_jammer_degrades_sinr_and_high_relay_restores_links() -> None:
    radio = RadioConfig()
    units = [
        UnitNode("u1", "INF-01", 39.934, 32.862),
        UnitNode("u2", "INF-02", 39.948, 32.938),
        UnitNode("u3", "VEH-01", 39.978, 32.918),
    ]
    far_relay = [RelayNode("s4", "Tepe-Bati-4", 39.935, 32.805, 1120.0, 15.0)]
    clean_res = evaluate_placement(units, far_relay, [], radio)
    jammed_res = evaluate_placement(
        units,
        far_relay,
        [JammerNode("J1", 39.9334, 32.8597, severity=0.95, tx_power_dbm=48.0)],
        radio,
    )
    assert jammed_res["avgSinrDb"] < clean_res["avgSinrDb"]

    # Doğu + KD yüksek röleleri eklendiğinde kapsama artmalı
    boosted_relays = far_relay + [
        RelayNode("s2", "Tepe-Dogu-2", 39.955, 32.945, 1240.0, 18.0),
        RelayNode("s6", "Tepe-KD-6", 39.980, 32.925, 1290.0, 20.0),
    ]
    restored = evaluate_placement(
        units,
        boosted_relays,
        [JammerNode("J1", 39.9334, 32.8597, severity=0.95, tx_power_dbm=48.0)],
        radio,
    )
    assert restored["connectedUnits"] >= jammed_res["connectedUnits"]
    assert restored["avgSinrDb"] > jammed_res["avgSinrDb"]


def test_fastapi_evaluate_and_matrix_endpoints() -> None:
    assert haversine_m(39.9334, 32.8597, 39.9334, 32.8597) == 0.0
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    payload = {
        "units": [
            {"unitId": "u1", "callsign": "CMD-01", "lat": 39.940, "lon": 32.885},
            {"unitId": "u2", "callsign": "VEH-01", "lat": 39.955, "lon": 32.940},
        ],
        "relays": [
            {"siteId": "s5", "name": "Tepe-Merkez-5", "lat": 39.940, "lon": 32.885, "elevationM": 1060.0},
            {"siteId": "s2", "name": "Tepe-Dogu-2", "lat": 39.955, "lon": 32.945, "elevationM": 1240.0},
        ],
        "jammingZones": [],
    }
    eval_resp = client.post("/api/propagation/evaluate", json=payload)
    assert eval_resp.status_code == 200
    body = eval_resp.json()
    assert body["totalUnits"] == 2
    assert body["connectedUnits"] == 2

    mat_resp = client.post("/api/propagation/matrix", json=payload)
    assert mat_resp.status_code == 200
    mat = mat_resp.json()
    assert len(mat["sinrMatrixDb"]) == 2
    assert len(mat["sinrMatrixDb"][0]) == 2
