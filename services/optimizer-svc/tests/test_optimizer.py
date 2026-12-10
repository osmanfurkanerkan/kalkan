"""optimizer-svc algoritma ve FastAPI uç nokta birim testleri."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from optimizer_svc.algorithms import (
    CoverageMatrix,
    optimize_genetic,
    optimize_greedy,
    optimize_random,
)
from optimizer_svc.app import app
from optimizer_svc.benchmark import CANDIDATE_SITES, build_scenarios, run_benchmark
from optimizer_svc.rl_env import RelayPlacementEnv
from optimizer_svc.rl_ppo import optimize_ppo, train_ppo_policy


def _tricky_greedy_trap_matrix() -> CoverageMatrix:
    """[ÖĞREN] Klasik Greedy tuzağı (Set Cover):
    - Site 0: U1, U2, U3'ü kapsar (3 birim)
    - Site 1: U1, U4'ü kapsar (2 birim)
    - Site 2: U2, U3, U5'i kapsar (3 birim)
    - Site 3: U1, U4, U5'i kapsar (3 birim) -> ama Site 2 + Site 3 birlikte 5/5 (100%) kapsar!
    Greedy önce Site 0'ı seçerse (3 birim), K=2 ile en fazla 4/5 veya 5/5 ulaşabilir;
    burada Site 0: {0,1,2} (3 birim, yüksek SINR) alırken Site 1:{0,1,3}, Site 2:{2,4,5} -> Site 1+2 = 6/6 (%100)!
    """
    # 6 birim, 4 aday site:
    # Site 0: birimler 0,1,2,3 (4 birim — Greedy'yi kendine çeker!)
    # Site 1: birimler 0,1,4   (3 birim)
    # Site 2: birimler 2,3,5   (3 birim) -> Site 1 + Site 2 = 6/6 (%100)!
    # Site 3: birim 4          (1 birim)
    conn = [
        [True, True, True, True, False, False],   # Site 0 (4 birim)
        [True, True, False, False, True, False],  # Site 1 (3 birim)
        [False, False, True, True, False, True],  # Site 2 (3 birim)
        [False, False, False, False, True, False],  # Site 3 (1 birim)
    ]
    sinr = [[18.0 if c else -12.0 for c in row] for row in conn]
    return CoverageMatrix(
        site_ids=["S0", "S1", "S2", "S3"],
        unit_ids=["U0", "U1", "U2", "U3", "U4", "U5"],
        sinr_db=sinr,
        connected=conn,
    )


def test_ga_escapes_greedy_local_optimum() -> None:
    mat = _tricky_greedy_trap_matrix()
    greedy_res = optimize_greedy(mat, max_relays=2)
    ga_res = optimize_genetic(mat, max_relays=2, population_size=30, generations=25, seed=7)

    # Greedy önce S0 (4 birim) seçer, sonra en fazla +1 ekleyip 5/6'da kalır!
    assert greedy_res.connected_units == 5
    # Genetik Algoritma {S1, S2} kombinasyonunu bulup 6/6 (%100) kapsama yakalar!
    assert ga_res.connected_units == 6
    assert ga_res.selected_site_ids == ["S1", "S2"]
    assert ga_res.score > greedy_res.score


def test_random_respects_max_relays_and_determinism() -> None:
    mat = _tricky_greedy_trap_matrix()
    r1 = optimize_random(mat, max_relays=2, seed=42)
    r2 = optimize_random(mat, max_relays=2, seed=42)
    assert r1.selected_site_ids == r2.selected_site_ids
    assert 1 <= r1.relay_count <= 2


def test_fastapi_optimize_all_and_health() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    mat = _tricky_greedy_trap_matrix()
    resp = client.post(
        "/api/optimize",
        json={
            "algorithm": "all",
            "maxRelays": 2,
            "seed": 7,
            "coverageMatrix": {
                "siteIds": mat.site_ids,
                "unitIds": mat.unit_ids,
                "sinrMatrixDb": mat.sinr_db,
                "connectedMatrix": mat.connected,
            },
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["bestAlgorithm"] in ("ga", "ppo")
    assert len(body["comparison"]) == 4
    assert body["best"]["connectedRatio"] == 1.0


def test_ppo_rl_env_training_and_inference(tmp_path) -> None:
    mat = _tricky_greedy_trap_matrix()
    env = RelayPlacementEnv(mat, max_relays=2)
    feats, mask = env.reset()
    assert feats.shape == (5, 9)
    assert bool(mask[env.stop_action]) is False  # İlk adımda STOP kapalı

    _, mask2, rew, done = env.step(1)
    assert bool(mask2[env.stop_action]) is True
    assert not done
    assert rew > 0.0

    weights_file = tmp_path / "ppo_test.npz"
    policy, stats = train_ppo_policy(iterations=25, episodes_per_iter=12, seed=42, save_path=weights_file)
    assert weights_file.exists()
    assert stats["trainSeconds"] < 15.0

    ppo_res = optimize_ppo(mat, max_relays=2, policy=policy)
    assert ppo_res.algorithm == "ppo"
    assert 1 <= ppo_res.relay_count <= 2
    assert ppo_res.connected_units >= 5


def test_benchmark_scenarios_and_runner_with_mock_http() -> None:
    scenarios = build_scenarios()
    assert len(scenarios) == 3
    assert len(CANDIDATE_SITES) == 12
    assert all(len(s["units"]) == 50 for s in scenarios)

    mat = _tricky_greedy_trap_matrix()
    mat_json = {
        "siteIds": mat.site_ids,
        "unitIds": mat.unit_ids,
        "sinrMatrixDb": mat.sinr_db,
        "connectedMatrix": mat.connected,
    }
    opt_json = {
        "algorithm": "ga",
        "selectedSiteIds": ["S1", "S2"],
        "connectedUnits": 6,
        "totalUnits": 6,
        "connectedRatio": 1.0,
        "avgSinrDb": 18.0,
        "relayCount": 2,
        "score": 99.3,
        "elapsedMs": 1.2,
    }

    def fake_post(url: str, json: dict) -> MagicMock:
        m = MagicMock()
        m.raise_for_status.return_value = None
        m.json.return_value = mat_json if url.endswith("/matrix") else opt_json
        return m

    with patch("optimizer_svc.benchmark.httpx.Client.post", side_effect=fake_post):
        rows = run_benchmark("http://prop", "http://opt", random_trials=2)
    assert len(rows) == 16  # 4 senaryo x 4 algoritma
