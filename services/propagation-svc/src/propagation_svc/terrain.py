"""Sentetik Ankara Sayısal Yükseklik Modeli (DEM) ve küresel mesafe araçları."""

from __future__ import annotations

import math

import numpy as np

EARTH_RADIUS_M = 6_371_000.0

# [NEDEN] scenario_db V1 içindeki 6 Ankara aday röle tepesi + merkezdeki doğal sırtlarla
#         uyumlu, deterministik Gaussian tepe toplamından oluşan sentetik DEM.
#         İleride aynı sample_elevation_m(lat, lon) arayüzünün arkasına gerçek SRTM GeoTIFF takılabilir.
_ANKARA_BASE_ELEVATION_M = 860.0
_TERRAIN_FEATURES: tuple[tuple[float, float, float, float], ...] = (
    # (lat, lon, peak_delta_m, sigma_deg)
    (39.985, 32.855, 320.0, 0.024),  # Tepe-Kuzey-1 (~1180 m)
    (39.955, 32.945, 380.0, 0.026),  # Tepe-Dogu-2  (~1240 m)
    (39.885, 32.885, 290.0, 0.025),  # Tepe-Guney-3 (~1150 m)
    (39.935, 32.805, 260.0, 0.024),  # Tepe-Bati-4  (~1120 m)
    (39.940, 32.885, 200.0, 0.018),  # Tepe-Merkez-5 (~1060 m)
    (39.980, 32.925, 430.0, 0.025),  # Tepe-KD-6    (~1290 m)
    # Görüş hattını (LOS) gerçekten sınayan 2 orta sırt:
    (39.958, 32.860, 290.0, 0.015),  # Kuzey-merkez sırtı
    (39.915, 32.915, 310.0, 0.016),  # Güneydoğu sırtı
)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """[FORMÜL] İki WGS84 noktası arasındaki küresel mesafeyi metre cinsinden döner."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def sample_elevation_m(lat: float, lon: float) -> float:
    """Verilen WGS84 koordinatındaki sentetik Ankara arazi yüksekliğini (metre) döner."""
    elev = _ANKARA_BASE_ELEVATION_M
    for f_lat, f_lon, peak_m, sigma in _TERRAIN_FEATURES:
        d2 = (lat - f_lat) ** 2 + (lon - f_lon) ** 2
        elev += peak_m * math.exp(-d2 / (2.0 * sigma * sigma))
    return elev


def terrain_profile(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    n_samples: int = 21,
) -> tuple[np.ndarray, np.ndarray]:
    """İki nokta arasındaki arazi kesitini (mesafeler_m, yükseklikler_m) vektörleri olarak çıkarır."""
    total_dist = haversine_m(lat1, lon1, lat2, lon2)
    t = np.linspace(0.0, 1.0, n_samples)
    lats = lat1 + t * (lat2 - lat1)
    lons = lon1 + t * (lon2 - lon1)

    elevs = np.full(n_samples, _ANKARA_BASE_ELEVATION_M, dtype=np.float64)
    for f_lat, f_lon, peak_m, sigma in _TERRAIN_FEATURES:
        d2 = (lats - f_lat) ** 2 + (lons - f_lon) ** 2
        elevs += peak_m * np.exp(-d2 / (2.0 * sigma * sigma))

    return t * total_dist, elevs
