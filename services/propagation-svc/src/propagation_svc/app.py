"""propagation-svc FastAPI HTTP uygulaması (:8006)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from prometheus_client import Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from propagation_svc.physics import (
    JammerNode,
    RadioConfig,
    RelayNode,
    UnitNode,
    evaluate_coverage_matrix,
    evaluate_placement,
)

EVAL_COUNTER = Counter(
    "kalkan_propagation_requests_total",
    "Toplam radyo yayilim degerlendirme istegi",
    ["endpoint"],
)
EVAL_LATENCY = Histogram(
    "kalkan_propagation_duration_seconds",
    "Radyo yayilim hesaplama suresi (sn)",
    ["endpoint"],
)

app = FastAPI(title="KALKAN propagation-svc", version="0.1.0")


class UnitIn(BaseModel):
    unitId: str
    callsign: str = ""
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    altitudeM: float | None = None


class RelayIn(BaseModel):
    siteId: str
    name: str = ""
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    elevationM: float | None = None
    mastHeightM: float = Field(default=15.0, ge=1.0, le=100.0)


class JammerIn(BaseModel):
    jammerId: str = "J1"
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    severity: float = Field(default=0.85, ge=0.0, le=1.0)
    txPowerDbm: float = Field(default=44.0, ge=10.0, le=60.0)


class RadioIn(BaseModel):
    freqMhz: float = Field(default=433.0, gt=30.0, lt=6000.0)
    txPowerDbm: float = 36.0
    txGainDbi: float = 6.0
    rxGainDbi: float = 2.0
    rxSensitivityDbm: float = -98.0
    sinrThresholdDb: float = 6.0
    pathLossExp: float = 2.65


class PropagationRequest(BaseModel):
    units: list[UnitIn]
    relays: list[RelayIn]
    jammingZones: list[JammerIn] = Field(default_factory=list)
    radio: RadioIn = Field(default_factory=RadioIn)


def _to_domain(req: PropagationRequest) -> tuple[list[UnitNode], list[RelayNode], list[JammerNode], RadioConfig]:
    units = [UnitNode(u.unitId, u.callsign or u.unitId, u.lat, u.lon, u.altitudeM) for u in req.units]
    relays = [
        RelayNode(r.siteId, r.name or r.siteId, r.lat, r.lon, r.elevationM, r.mastHeightM) for r in req.relays
    ]
    jammers = [JammerNode(j.jammerId, j.lat, j.lon, j.severity, j.txPowerDbm) for j in req.jammingZones]
    radio = RadioConfig(
        freq_mhz=req.radio.freqMhz,
        tx_power_dbm=req.radio.txPowerDbm,
        tx_gain_dbi=req.radio.txGainDbi,
        rx_gain_dbi=req.radio.rxGainDbi,
        rx_sensitivity_dbm=req.radio.rxSensitivityDbm,
        sinr_threshold_db=req.radio.sinrThresholdDb,
        path_loss_exp=req.radio.pathLossExp,
    )
    return units, relays, jammers, radio


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "propagation-svc", "model": "fspl-logdist-knife-edge-sinr"}


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type="text/plain; version=0.0.4")


@app.post("/api/propagation/evaluate")
def evaluate_endpoint(req: PropagationRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    units, relays, jammers, radio = _to_domain(req)
    result = evaluate_placement(units, relays, jammers, radio)
    EVAL_COUNTER.labels(endpoint="evaluate").inc()
    EVAL_LATENCY.labels(endpoint="evaluate").observe(time.perf_counter() - t0)
    return result


@app.post("/api/propagation/matrix")
def matrix_endpoint(req: PropagationRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    units, relays, jammers, radio = _to_domain(req)
    result = evaluate_coverage_matrix(units, relays, jammers, radio)
    EVAL_COUNTER.labels(endpoint="matrix").inc()
    EVAL_LATENCY.labels(endpoint="matrix").observe(time.perf_counter() - t0)
    return result
