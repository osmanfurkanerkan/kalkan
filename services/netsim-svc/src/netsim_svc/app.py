"""netsim-svc FastAPI HTTP uygulaması (:8008)."""

from __future__ import annotations

import time
from typing import Any

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from prometheus_client import Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from netsim_svc.simulator import SimLink, SimRelay, simulate_network

SIM_COUNTER = Counter("kalkan_netsim_runs_total", "Toplam ag simulasyonu calistirma sayisi")
SIM_LATENCY = Histogram("kalkan_netsim_duration_seconds", "Ag simulasyonu suresi (sn)")

app = FastAPI(title="KALKAN netsim-svc", version="0.1.0")


class RelayIn(BaseModel):
    siteId: str
    name: str = ""
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)


class LinkIn(BaseModel):
    unitId: str
    callsign: str = ""
    connected: bool
    bestRelaySiteId: str | None = None
    sinrDb: float = 0.0


class SimulateRequest(BaseModel):
    selectedRelays: list[RelayIn]
    links: list[LinkIn]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "netsim-svc", "engine": "networkx-multihop"}


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type="text/plain; version=0.0.4")


@app.post("/api/netsim/simulate")
def simulate_endpoint(req: SimulateRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    relays = [SimRelay(r.siteId, r.name or r.siteId, r.lat, r.lon) for r in req.selectedRelays]
    links = [
        SimLink(l.unitId, l.callsign or l.unitId, l.connected, l.bestRelaySiteId, l.sinrDb)
        for l in req.links
    ]
    res = simulate_network(relays, links)
    SIM_COUNTER.inc()
    SIM_LATENCY.observe(time.perf_counter() - t0)
    return res
