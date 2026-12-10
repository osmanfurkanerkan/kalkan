"""optimizer-svc FastAPI HTTP uygulaması (:8007)."""

from __future__ import annotations

import os
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from prometheus_client import Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from optimizer_svc.algorithms import (
    CoverageMatrix,
    OptimizationResult,
    optimize_genetic,
    optimize_greedy,
    optimize_random,
)
from optimizer_svc.rl_ppo import optimize_ppo

PROPAGATION_URL = os.getenv("PROPAGATION_SVC_URL", "http://localhost:8006")

OPT_COUNTER = Counter(
    "kalkan_optimizer_runs_total",
    "Calistirilan optimizasyon sayisi",
    ["algorithm"],
)
OPT_LATENCY = Histogram(
    "kalkan_optimizer_duration_seconds",
    "Optimizasyon suresi (sn)",
    ["algorithm"],
)

app = FastAPI(title="KALKAN optimizer-svc", version="0.1.0")


class MatrixIn(BaseModel):
    siteIds: list[str]
    unitIds: list[str]
    sinrMatrixDb: list[list[float]]
    connectedMatrix: list[list[bool]]


class OptimizeRequest(BaseModel):
    algorithm: Literal["random", "greedy", "ga", "ppo", "all"] = "ga"
    maxRelays: int = Field(default=3, ge=1, le=20)
    relayPenalty: float = Field(default=3.5, ge=0.0, le=30.0)
    seed: int = 42
    # [NEDEN] Matris doğrudan verilebilir (hızlı test/orchestrator) veya units/relays/jammingZones
    #         verilirse propagation-svc'ye HTTP ile canlı istek atılır.
    coverageMatrix: MatrixIn | None = None
    units: list[dict[str, Any]] | None = None
    relays: list[dict[str, Any]] | None = None
    jammingZones: list[dict[str, Any]] = Field(default_factory=list)
    radio: dict[str, Any] | None = None


def _result_to_dict(res: OptimizationResult) -> dict[str, Any]:
    return {
        "algorithm": res.algorithm,
        "selectedSiteIds": res.selected_site_ids,
        "connectedUnits": res.connected_units,
        "totalUnits": res.total_units,
        "connectedRatio": res.connected_ratio,
        "avgSinrDb": res.avg_sinr_db,
        "relayCount": res.relay_count,
        "score": res.score,
        "elapsedMs": res.elapsed_ms,
    }


def _fetch_matrix_from_propagation(req: OptimizeRequest) -> CoverageMatrix:
    if req.coverageMatrix is not None:
        m = req.coverageMatrix
        return CoverageMatrix(
            site_ids=m.siteIds,
            unit_ids=m.unitIds,
            sinr_db=m.sinrMatrixDb,
            connected=m.connectedMatrix,
        )

    if not req.units or not req.relays:
        raise HTTPException(
            status_code=400,
            detail="Either coverageMatrix or both units and relays must be provided",
        )

    payload: dict[str, Any] = {
        "units": req.units,
        "relays": req.relays,
        "jammingZones": req.jammingZones,
    }
    if req.radio:
        payload["radio"] = req.radio

    try:
        resp = httpx.post(f"{PROPAGATION_URL}/api/propagation/matrix", json=payload, timeout=10.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"propagation-svc call failed: {exc}") from exc

    return CoverageMatrix(
        site_ids=data["siteIds"],
        unit_ids=data["unitIds"],
        sinr_db=data["sinrMatrixDb"],
        connected=data["connectedMatrix"],
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "optimizer-svc", "algorithms": "random,greedy,ga,ppo"}


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type="text/plain; version=0.0.4")


@app.post("/api/optimize")
def optimize_endpoint(req: OptimizeRequest) -> dict[str, Any]:
    matrix = _fetch_matrix_from_propagation(req)

    def run_one(algo: str) -> OptimizationResult:
        if algo == "random":
            res = optimize_random(matrix, req.maxRelays, seed=req.seed, relay_penalty=req.relayPenalty)
        elif algo == "greedy":
            res = optimize_greedy(matrix, req.maxRelays, relay_penalty=req.relayPenalty)
        elif algo == "ppo":
            res = optimize_ppo(matrix, req.maxRelays, relay_penalty=req.relayPenalty)
        else:
            res = optimize_genetic(matrix, req.maxRelays, seed=req.seed, relay_penalty=req.relayPenalty)
        OPT_COUNTER.labels(algorithm=algo).inc()
        OPT_LATENCY.labels(algorithm=algo).observe(res.elapsed_ms / 1000.0)
        return res

    if req.algorithm == "all":
        results = [run_one("random"), run_one("greedy"), run_one("ga"), run_one("ppo")]
        best = max(results, key=lambda r: r.score)
        return {
            "bestAlgorithm": best.algorithm,
            "best": _result_to_dict(best),
            "comparison": [_result_to_dict(r) for r in results],
        }

    res = run_one(req.algorithm)
    return _result_to_dict(res)
