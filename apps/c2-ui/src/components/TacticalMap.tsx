"use client";

import { useEffect, useRef } from "react";
import L from "leaflet";
import type { AlertDto, PlanDto, RelaySiteDto, SensorDto, UnitPositionDto } from "@/lib/types";

interface Props {
  sensors: SensorDto[];
  alerts: AlertDto[];
  units?: UnitPositionDto[];
  relaySites?: RelaySiteDto[];
  activePlan?: PlanDto | null;
  proposedPlan?: PlanDto | null;
  selectedSensor: string;
  onSelectSensor: (code: string) => void;
}

const UNIT_COLORS: Record<string, string> = {
  command: "#facc15",
  relay: "#22d3ee",
  vehicle: "#60a5fa",
  infantry: "#34d399",
};

// Varsayılan simülasyon sensörleri tek site noktasında birleşmişse haritada ayırt edilebilir ofset verir.
const SENSOR_OFFSETS: Record<string, [number, number]> = {
  S1: [39.9334, 32.8597],
  S2: [39.9620, 32.9120],
  S3: [39.9040, 32.8980],
};

export default function TacticalMap({
  sensors,
  alerts,
  units = [],
  relaySites = [],
  activePlan = null,
  proposedPlan = null,
  selectedSensor,
  onSelectSensor,
}: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [39.9334, 32.885],
      zoom: 12,
      zoomControl: true,
    });

    // [NEDEN] API anahtarı gerektirmeyen standart OpenStreetMap katmanı + CSS koyu taktik filtre
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(map);

    layerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = layerRef.current;
    if (!group) return;
    group.clearLayers();

    const activeJammingSensors = new Set(
      alerts.filter((a) => a.status !== "resolved").map((a) => a.sensorId)
    );

    const list: Array<{ code: string; freqMHz: number; lat: number; lon: number }> =
      sensors.length > 0
        ? sensors.map((s) => {
            const fallback = SENSOR_OFFSETS[s.code];
            const lat = fallback ? fallback[0] : s.lat;
            const lon = fallback ? fallback[1] : s.lon;
            return { code: s.code, freqMHz: s.centerFreqHz / 1e6, lat, lon };
          })
        : Object.entries(SENSOR_OFFSETS).map(([code, [lat, lon]]) => ({
            code,
            freqMHz: 433.0,
            lat,
            lon,
          }));

    for (const s of list) {
      const isJammed = activeJammingSensors.has(s.code);
      const isSelected = s.code === selectedSensor;

      if (isJammed) {
        L.circle([s.lat, s.lon], {
          radius: 1700,
          color: "#ef4444",
          fillColor: "#ef4444",
          fillOpacity: 0.22,
          weight: 2,
          dashArray: "6 4",
        }).addTo(group);
      }

      const marker = L.circleMarker([s.lat, s.lon], {
        radius: isSelected ? 11 : 8,
        color: isJammed ? "#f87171" : isSelected ? "#38bdf8" : "#4ade80",
        fillColor: isJammed ? "#dc2626" : isSelected ? "#0284c7" : "#16a34a",
        fillOpacity: 0.9,
        weight: 2,
      }).addTo(group);

      marker.bindTooltip(
        `<b>${s.code}</b> — ${s.freqMHz.toFixed(2)} MHz<br/>${isJammed ? "⚠️ AKTİF JAMMING" : "✅ TEMİZ"}`,
        { direction: "top" }
      );
      marker.on("click", () => onSelectSensor(s.code));
    }

    // [ÖĞREN] Faz 8 — Modül B aday röle tepeleri (PostGIS relay_candidate_site)
    for (const site of relaySites) {
      const m = L.circleMarker([site.lat, site.lon], {
        radius: 6,
        color: "#f59e0b",
        fillColor: "#78350f",
        fillOpacity: 0.75,
        weight: 2,
        dashArray: "3 3",
      }).addTo(group);
      m.bindTooltip(
        `<b>⛰️ ${site.name}</b><br/>Rakım: ${Math.round(site.elevationM)} m · Direk: ${site.maxMastHeightM} m`,
        { direction: "top" }
      );
    }

    // [ÖĞREN] Faz 8 — Go telemetry-gateway + Redis GEO üzerinden gelen canlı 50 taktik birim
    for (const u of units) {
      const color = UNIT_COLORS[u.unitType] ?? "#94a3b8";
      const m = L.circleMarker([u.lat, u.lon], {
        radius: u.unitType === "command" ? 6 : u.unitType === "relay" ? 5 : 4,
        color,
        fillColor: color,
        fillOpacity: 0.85,
        weight: 1.5,
      }).addTo(group);
      m.bindTooltip(
        `<b>${u.callsign}</b> (${u.unitType})<br/>Hız: ${u.speedMps.toFixed(1)} m/s · Rakım: ${Math.round(u.altitudeM)} m`,
        { direction: "top" }
      );
    }

    // [ÖĞREN] Faz 10 — Aktif (Onaylı) röle planı: yeşil kapsama halkaları
    if (activePlan) {
      for (const p of activePlan.placements) {
        L.circle([p.lat, p.lon], {
          radius: 2600,
          color: "#10b981",
          fillColor: "#10b981",
          fillOpacity: 0.10,
          weight: 2,
        }).addTo(group);
        const rm = L.circleMarker([p.lat, p.lon], {
          radius: 9,
          color: "#34d399",
          fillColor: "#059669",
          fillOpacity: 0.9,
          weight: 2.5,
        }).addTo(group);
        rm.bindTooltip(`<b>✅ AKTİF RÖLE: ${p.siteName}</b><br/>Rakım: ${Math.round(p.elevationM)} m`, {
          direction: "top",
        });
      }
    }

    // [ÖĞREN] Faz 10 — Önerilen (Onay Bekleyen) röle planı: mor kesikli halkalar (eski vs yeni karşılaştırma)
    if (proposedPlan) {
      for (const p of proposedPlan.placements) {
        L.circle([p.lat, p.lon], {
          radius: 2600,
          color: "#a855f7",
          fillColor: "#a855f7",
          fillOpacity: 0.12,
          weight: 2,
          dashArray: "6 5",
        }).addTo(group);
        const pm = L.circleMarker([p.lat, p.lon], {
          radius: 10,
          color: "#e9d5ff",
          fillColor: "#9333ea",
          fillOpacity: 0.9,
          weight: 2.5,
        }).addTo(group);
        pm.bindTooltip(`<b>🟣 ÖNERİLEN RÖLE: ${p.siteName}</b><br/>Onay bekliyor (Human-in-the-Loop)`, {
          direction: "top",
        });
      }
    }
  }, [sensors, alerts, units, relaySites, activePlan, proposedPlan, selectedSensor, onSelectSensor]);

  return (
    <div
      ref={containerRef}
      style={{ width: "100%", height: "340px", borderRadius: "8px", overflow: "hidden", border: "1px solid #1e293b" }}
    />
  );
}
