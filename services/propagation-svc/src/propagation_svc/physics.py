"""433 MHz UHF taktik radyo yayılımı, ITU-R P.526 Knife-Edge kırınım ve Jammer SINR fiziği."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from propagation_svc.terrain import haversine_m, sample_elevation_m, terrain_profile

SPEED_OF_LIGHT_MPS = 299_792_458.0
# [ÖĞREN] 25 kHz taktik UHF kanalı için termal gürültü tabanı: -174 + 10*log10(25000) + 12 dB (NF) ≈ -118 dBm.
#         Kentsel/saha arka plan gürültüsüyle güvenli taban: -108 dBm.
THERMAL_NOISE_DBM = -108.0


@dataclass(frozen=True)
class RadioConfig:
    freq_mhz: float = 433.0
    tx_power_dbm: float = 36.0
    tx_gain_dbi: float = 6.0
    rx_gain_dbi: float = 2.0
    rx_sensitivity_dbm: float = -98.0
    sinr_threshold_db: float = 6.0
    path_loss_exp: float = 2.65
    rx_antenna_height_m: float = 2.0


@dataclass(frozen=True)
class UnitNode:
    unit_id: str
    callsign: str
    lat: float
    lon: float
    altitude_m: float | None = None


@dataclass(frozen=True)
class RelayNode:
    site_id: str
    name: str
    lat: float
    lon: float
    elevation_m: float | None = None
    mast_height_m: float = 15.0


@dataclass(frozen=True)
class JammerNode:
    jammer_id: str
    lat: float
    lon: float
    severity: float = 0.85
    tx_power_dbm: float = 44.0
    mast_height_m: float = 10.0


def dbm_to_mw(dbm: float) -> float:
    return 10.0 ** (dbm / 10.0)


def mw_to_dbm(mw: float) -> float:
    return 10.0 * math.log10(max(mw, 1e-18))


def fspl_log_distance_db(distance_m: float, freq_mhz: float, path_loss_exp: float = 2.65) -> float:
    """[FORMÜL] Serbest uzay referans mesafesi (d0=100 m) + Log-Distance kırsal/taktik yol kaybı (dB).
    PL(d) = FSPL(d0) + 10 * n * log10(d / d0)
    """
    d = max(distance_m, 10.0)
    d0 = 100.0
    fspl_d0 = 32.44 + 20.0 * math.log10(d0 / 1000.0) + 20.0 * math.log10(freq_mhz)
    if d <= d0:
        return 32.44 + 20.0 * math.log10(d / 1000.0) + 20.0 * math.log10(freq_mhz)
    return fspl_d0 + 10.0 * path_loss_exp * math.log10(d / d0)


def knife_edge_diffraction_db(
    tx_lat: float,
    tx_lon: float,
    tx_abs_alt_m: float,
    rx_lat: float,
    rx_lon: float,
    rx_abs_alt_m: float,
    freq_mhz: float,
    n_samples: int = 21,
) -> float:
    """[FORMÜL] ITU-R P.526 tek keskin kenar (Knife-Edge) arazi kırınım kaybı.
    Verici-alıcı doğrusu arazi tepesinden ne kadar engelleniyorsa Fresnel parametresi (v) büyür.
    """
    dists, elevs = terrain_profile(tx_lat, tx_lon, rx_lat, rx_lon, n_samples=n_samples)
    total_d = float(dists[-1])
    if total_d < 50.0:
        return 0.0

    wavelength_m = SPEED_OF_LIGHT_MPS / (freq_mhz * 1e6)
    # Ara noktalar (uç noktalar hariç)
    d1 = dists[1:-1]
    d2 = total_d - d1
    t = d1 / total_d
    # Dünya eğriliği düzeltmesi (4/3 etkin yer yarıçapı — standart RF mühendisliği yaklaşımı)
    earth_bulge = (d1 * d2) / (2.0 * (4.0 / 3.0) * 6_371_000.0)
    los_alt = tx_abs_alt_m + t * (rx_abs_alt_m - tx_abs_alt_m)
    clearance_obstruction = (elevs[1:-1] + earth_bulge) - los_alt

    v_values = clearance_obstruction * np.sqrt(2.0 * total_d / (wavelength_m * d1 * d2))
    v_max = float(np.max(v_values))
    if v_max <= -0.78:
        return 0.0
    # ITU-R P.526 kapalı form yaklaşımı: J(v) = 6.9 + 20*log10(sqrt((v-0.1)^2 + 1) + v - 0.1)
    return float(max(0.0, 6.9 + 20.0 * math.log10(math.sqrt((v_max - 0.1) ** 2 + 1.0) + v_max - 0.1)))


def link_rx_power_dbm(
    tx_lat: float,
    tx_lon: float,
    tx_abs_alt_m: float,
    rx_lat: float,
    rx_lon: float,
    rx_abs_alt_m: float,
    tx_power_dbm: float,
    tx_gain_dbi: float,
    rx_gain_dbi: float,
    freq_mhz: float,
    path_loss_exp: float,
) -> tuple[float, float, float]:
    """Alınan sinyal gücü (dBm), temel yol kaybı (dB) ve arazi kırınım kaybını (dB) hesaplar."""
    dist_m = haversine_m(tx_lat, tx_lon, rx_lat, rx_lon)
    pl_db = fspl_log_distance_db(dist_m, freq_mhz, path_loss_exp)
    diff_db = knife_edge_diffraction_db(
        tx_lat, tx_lon, tx_abs_alt_m, rx_lat, rx_lon, rx_abs_alt_m, freq_mhz
    )
    rx_dbm = tx_power_dbm + tx_gain_dbi + rx_gain_dbi - pl_db - diff_db
    return rx_dbm, pl_db, diff_db


def compute_jammer_interference_mw(
    unit: UnitNode,
    jammers: list[JammerNode],
    radio: RadioConfig,
) -> float:
    """Aktif jammer'ların birim anteninde oluşturduğu toplam parazit gücünü (mW) hesaplar."""
    unit_ground = unit.altitude_m if unit.altitude_m is not None else sample_elevation_m(unit.lat, unit.lon)
    rx_abs = unit_ground + radio.rx_antenna_height_m
    total_mw = 0.0

    for jam in jammers:
        jam_ground = sample_elevation_m(jam.lat, jam.lon)
        jam_abs = jam_ground + jam.mast_height_m
        # Şiddet (0..1) jammer efektif çıkış gücünü 34..46 dBm aralığında ölçekler
        eff_tx = jam.tx_power_dbm + 6.0 * (jam.severity - 0.85)
        jam_rx_dbm, _, _ = link_rx_power_dbm(
            jam.lat,
            jam.lon,
            jam_abs,
            unit.lat,
            unit.lon,
            rx_abs,
            tx_power_dbm=eff_tx,
            tx_gain_dbi=3.0,
            rx_gain_dbi=radio.rx_gain_dbi,
            freq_mhz=radio.freq_mhz,
            path_loss_exp=radio.path_loss_exp,
        )
        total_mw += dbm_to_mw(jam_rx_dbm)
    return total_mw


def evaluate_coverage_matrix(
    units: list[UnitNode],
    candidate_sites: list[RelayNode],
    jammers: list[JammerNode],
    radio: RadioConfig,
) -> dict[str, object]:
    """[NEDEN] Tüm aday tepeler × birimler için tek seferde fiziksel SINR matrisi üretir.
    optimizer-svc bu matrisi kullanarak 1000+ genetik/greedy yerleşimi 10 ms altında puanlar!
    """
    noise_mw = dbm_to_mw(THERMAL_NOISE_DBM)
    jam_mw_per_unit = [compute_jammer_interference_mw(u, jammers, radio) for u in units]

    sinr_matrix: list[list[float]] = []
    rx_matrix: list[list[float]] = []
    connected_matrix: list[list[bool]] = []
    diffraction_matrix: list[list[float]] = []

    for site in candidate_sites:
        site_ground = (
            site.elevation_m if site.elevation_m is not None else sample_elevation_m(site.lat, site.lon)
        )
        tx_abs = site_ground + site.mast_height_m

        row_sinr: list[float] = []
        row_rx: list[float] = []
        row_conn: list[bool] = []
        row_diff: list[float] = []

        for u_idx, u in enumerate(units):
            u_ground = u.altitude_m if u.altitude_m is not None else sample_elevation_m(u.lat, u.lon)
            rx_abs = u_ground + radio.rx_antenna_height_m

            rx_dbm, _, diff_db = link_rx_power_dbm(
                site.lat,
                site.lon,
                tx_abs,
                u.lat,
                u.lon,
                rx_abs,
                tx_power_dbm=radio.tx_power_dbm,
                tx_gain_dbi=radio.tx_gain_dbi,
                rx_gain_dbi=radio.rx_gain_dbi,
                freq_mhz=radio.freq_mhz,
                path_loss_exp=radio.path_loss_exp,
            )
            total_interf_dbm = mw_to_dbm(noise_mw + jam_mw_per_unit[u_idx])
            sinr_db = rx_dbm - total_interf_dbm
            is_conn = (rx_dbm >= radio.rx_sensitivity_dbm) and (sinr_db >= radio.sinr_threshold_db)

            row_sinr.append(round(sinr_db, 2))
            row_rx.append(round(rx_dbm, 2))
            row_conn.append(is_conn)
            row_diff.append(round(diff_db, 2))

        sinr_matrix.append(row_sinr)
        rx_matrix.append(row_rx)
        connected_matrix.append(row_conn)
        diffraction_matrix.append(row_diff)

    return {
        "siteIds": [s.site_id for s in candidate_sites],
        "unitIds": [u.unit_id for u in units],
        "sinrMatrixDb": sinr_matrix,
        "rxPowerMatrixDbm": rx_matrix,
        "connectedMatrix": connected_matrix,
        "diffractionMatrixDb": diffraction_matrix,
    }


def evaluate_placement(
    units: list[UnitNode],
    active_relays: list[RelayNode],
    jammers: list[JammerNode],
    radio: RadioConfig,
) -> dict[str, object]:
    """Seçili röle yerleşimi için her birimin en iyi rölesini, SINR'ını ve toplam kapsama oranını döner."""
    if not units:
        return {
            "totalUnits": 0,
            "connectedUnits": 0,
            "connectedRatio": 0.0,
            "avgSinrDb": 0.0,
            "links": [],
        }

    if not active_relays:
        return {
            "totalUnits": len(units),
            "connectedUnits": 0,
            "connectedRatio": 0.0,
            "avgSinrDb": -30.0,
            "links": [
                {
                    "unitId": u.unit_id,
                    "callsign": u.callsign,
                    "connected": False,
                    "bestRelaySiteId": None,
                    "rxPowerDbm": -140.0,
                    "sinrDb": -30.0,
                    "diffractionLossDb": 0.0,
                }
                for u in units
            ],
        }

    mat = evaluate_coverage_matrix(units, active_relays, jammers, radio)
    sinr_m: list[list[float]] = mat["sinrMatrixDb"]  # type: ignore[assignment]
    rx_m: list[list[float]] = mat["rxPowerMatrixDbm"]  # type: ignore[assignment]
    conn_m: list[list[bool]] = mat["connectedMatrix"]  # type: ignore[assignment]
    diff_m: list[list[float]] = mat["diffractionMatrixDb"]  # type: ignore[assignment]

    links = []
    connected_count = 0
    sinr_sum = 0.0

    for u_idx, u in enumerate(units):
        best_r = max(range(len(active_relays)), key=lambda r_idx: sinr_m[r_idx][u_idx])
        is_conn = conn_m[best_r][u_idx]
        if is_conn:
            connected_count += 1
        sinr_val = sinr_m[best_r][u_idx]
        sinr_sum += sinr_val
        links.append(
            {
                "unitId": u.unit_id,
                "callsign": u.callsign,
                "connected": is_conn,
                "bestRelaySiteId": active_relays[best_r].site_id if is_conn else None,
                "rxPowerDbm": rx_m[best_r][u_idx],
                "sinrDb": sinr_val,
                "diffractionLossDb": diff_m[best_r][u_idx],
            }
        )

    return {
        "totalUnits": len(units),
        "connectedUnits": connected_count,
        "connectedRatio": round(connected_count / len(units), 4),
        "avgSinrDb": round(sinr_sum / len(units), 2),
        "links": links,
    }
