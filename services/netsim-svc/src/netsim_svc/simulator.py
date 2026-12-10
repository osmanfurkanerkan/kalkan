"""Çok-sekmeli (multi-hop) röle topolojisi üzerinde gecikme ve paket kaybı KPI simülatörü."""

from __future__ import annotations

import math
from dataclasses import dataclass

import networkx as nx

EARTH_RADIUS_M = 6_371_000.0
RELAY_BACKBONE_RANGE_M = 25_000.0


@dataclass(frozen=True)
class SimRelay:
    site_id: str
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class SimLink:
    unit_id: str
    callsign: str
    connected: bool
    best_relay_site_id: str | None
    sinr_db: float


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _link_residual_per(sinr_db: float) -> float:
    """[FORMÜL] Tek sekmedeki paket hata oranı (PER) + 2 yeniden denemeli (ARQ) artık kayıp.
    Yüksek SINR (>18 dB) neredeyse sıfır kayıp; sınır SINR (~6 dB) belirgin ARQ kaybı üretir.
    """
    raw_per = 1.0 / (1.0 + math.exp(0.55 * (sinr_db - 5.0)))
    # 2 ARQ tekrarı (toplam 3 iletim denemesi): artık kayıp = raw_per^3
    return min(0.95, raw_per ** 3)


def _access_link_latency_ms(sinr_db: float, attached_units: int) -> float:
    """[FORMÜL] Erişim bağı gecikmesi (ms): radyo çerçeveleme (12 ms) + SINR ARQ ek yükü + röle kuyruk yükü."""
    arq_penalty = 0.0
    if sinr_db < 10.0:
        arq_penalty = 14.0
    elif sinr_db < 16.0:
        arq_penalty = 5.0
    queue_delay = 0.45 * max(0, attached_units - 1)
    return 12.0 + arq_penalty + queue_delay


def simulate_network(
    relays: list[SimRelay],
    links: list[SimLink],
) -> dict[str, object]:
    """[ÖĞREN] NetworkX grafında röle-birim ve röle-röle omurga bağlarını kurup
    komuta düğümüne (CMD-* veya en merkezi röle) en kısa yol (Dijkstra) gecikme ve
    paket kaybı KPI'larını hesaplar.
    """
    total_units = len(links)
    if total_units == 0 or not relays:
        return {
            "totalUnits": total_units,
            "connectedUnits": 0,
            "connectedRatio": 0.0,
            "avgLatencyMs": 0.0,
            "packetLossPct": 100.0 if total_units > 0 else 0.0,
            "avgHops": 0.0,
            "relayCount": len(relays),
            "score": 0.0,
        }

    g = nx.Graph()
    relay_ids = {r.site_id for r in relays}

    for r in relays:
        g.add_node(f"R:{r.site_id}", kind="relay")

    # 1) Röleler arası omurga (backhaul) bağları
    for i in range(len(relays)):
        for j in range(i + 1, len(relays)):
            dist_m = _haversine_m(relays[i].lat, relays[i].lon, relays[j].lat, relays[j].lon)
            if dist_m <= RELAY_BACKBONE_RANGE_M:
                lat_ms = 6.0 + (dist_m / 1000.0) * 0.25
                g.add_edge(
                    f"R:{relays[i].site_id}",
                    f"R:{relays[j].site_id}",
                    latency_ms=lat_ms,
                    loss=0.002,
                )

    # 2) Her röleye bağlı birim sayısını say (kuyruk gecikmesi için)
    relay_load: dict[str, int] = {r.site_id: 0 for r in relays}
    for lnk in links:
        if lnk.connected and lnk.best_relay_site_id in relay_ids:
            relay_load[lnk.best_relay_site_id] += 1

    # 3) Birim -> en iyi röle erişim bağları
    for lnk in links:
        u_node = f"U:{lnk.unit_id}"
        g.add_node(u_node, kind="unit", callsign=lnk.callsign)
        if lnk.connected and lnk.best_relay_site_id in relay_ids:
            lat_ms = _access_link_latency_ms(lnk.sinr_db, relay_load[lnk.best_relay_site_id])
            per = _link_residual_per(lnk.sinr_db)
            g.add_edge(u_node, f"R:{lnk.best_relay_site_id}", latency_ms=lat_ms, loss=per)

    # 4) Kök düğüm: bağlı bir CMD-* birimi varsa o, yoksa en yüksek dereceli röle
    cmd_root = next(
        (f"U:{lnk.unit_id}" for lnk in links if lnk.connected and lnk.callsign.upper().startswith("CMD")),
        None,
    )
    if cmd_root is None:
        best_relay = max(relays, key=lambda r: relay_load[r.site_id])
        root_node = f"R:{best_relay.site_id}"
    else:
        root_node = cmd_root

    latencies: list[float] = []
    hops_list: list[int] = []
    losses: list[float] = []
    reachable_units = 0

    for lnk in links:
        u_node = f"U:{lnk.unit_id}"
        if u_node == root_node:
            reachable_units += 1
            latencies.append(0.0)
            hops_list.append(0)
            losses.append(0.0)
            continue

        if nx.has_path(g, u_node, root_node):
            path = nx.shortest_path(g, source=u_node, target=root_node, weight="latency_ms")
            path_lat = 0.0
            delivery_prob = 1.0
            for a, b in zip(path[:-1], path[1:]):
                edge = g[a][b]
                path_lat += float(edge["latency_ms"])
                delivery_prob *= 1.0 - float(edge["loss"])
            reachable_units += 1
            latencies.append(path_lat)
            hops_list.append(len(path) - 1)
            losses.append(1.0 - delivery_prob)

    connected_ratio = reachable_units / total_units
    avg_latency_ms = sum(latencies) / len(latencies) if latencies else 0.0
    avg_hops = sum(hops_list) / len(hops_list) if hops_list else 0.0
    # [NEDEN] Ulaşılamayan birimler %100 paket kaybı yaşadığı için genel ağ kaybına yansıtılır.
    disconnected_count = total_units - reachable_units
    overall_loss = (sum(losses) + disconnected_count * 1.0) / total_units
    packet_loss_pct = overall_loss * 100.0

    # [FORMÜL] Genel plan KPI skoru (0..100): yüksek kapsama +, düşük gecikme/kayıp/röle +
    raw_score = (
        100.0 * connected_ratio
        - 0.25 * avg_latency_ms
        - 0.40 * packet_loss_pct
        - 2.0 * len(relays)
    )
    score = max(0.0, min(100.0, raw_score))

    return {
        "totalUnits": total_units,
        "connectedUnits": reachable_units,
        "connectedRatio": round(connected_ratio, 4),
        "avgLatencyMs": round(avg_latency_ms, 2),
        "packetLossPct": round(packet_loss_pct, 2),
        "avgHops": round(avg_hops, 2),
        "relayCount": len(relays),
        "score": round(score, 2),
    }
