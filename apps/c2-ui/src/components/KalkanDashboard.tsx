"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import * as signalR from "@microsoft/signalr";
import type { AlertDto, DetectionDto, FrameDto, PlanDto, RelaySiteDto, SensorDto, UnitPositionDto } from "@/lib/types";

const TacticalMap = dynamic(() => import("@/components/TacticalMap"), { ssr: false });

const SPECTRUM_API = process.env.NEXT_PUBLIC_SPECTRUM_API_URL || "http://localhost:8082";
const ALERT_API = process.env.NEXT_PUBLIC_ALERT_API_URL || "http://localhost:8083";
const TELEMETRY_API = process.env.NEXT_PUBLIC_TELEMETRY_API_URL || "http://localhost:8084";
const SCENARIO_API = process.env.NEXT_PUBLIC_SCENARIO_API_URL || "http://localhost:8085";
const ORCHESTRATOR_API = process.env.NEXT_PUBLIC_ORCHESTRATOR_API_URL || "http://localhost:8086";
const DEFAULT_SCENARIO_ID = "10000000-0000-0000-0000-000000000001";

export default function KalkanDashboard() {
  const [sensors, setSensors] = useState<SensorDto[]>([]);
  const [selectedSensor, setSelectedSensor] = useState<string>("S1");
  const [alerts, setAlerts] = useState<AlertDto[]>([]);
  const [frames, setFrames] = useState<FrameDto[]>([]);
  const [selectedFrameIdx, setSelectedFrameIdx] = useState<number>(0);
  const [detections, setDetections] = useState<DetectionDto[]>([]);
  const [units, setUnits] = useState<UnitPositionDto[]>([]);
  const [relaySites, setRelaySites] = useState<RelaySiteDto[]>([]);
  const [plans, setPlans] = useState<PlanDto[]>([]);
  const [replanning, setReplanning] = useState<boolean>(false);
  const [busyPlanId, setBusyPlanId] = useState<string | null>(null);
  const [hubStatus, setHubStatus] = useState<"connected" | "reconnecting" | "offline">("offline");
  const [busyAlertId, setBusyAlertId] = useState<string | null>(null);

  const loadSnapshot = useCallback(async (sensorCode: string) => {
    try {
      const [sRes, aRes, fRes, dRes] = await Promise.all([
        fetch(`${SPECTRUM_API}/api/sensors`),
        fetch(`${ALERT_API}/api/alerts?limit=50`),
        fetch(`${SPECTRUM_API}/api/sensors/${sensorCode}/frames?limit=16`),
        fetch(`${SPECTRUM_API}/api/sensors/${sensorCode}/detections`),
      ]);
      if (sRes.ok) setSensors(await sRes.json());
      if (aRes.ok) setAlerts(await aRes.json());
      if (fRes.ok) {
        const list: FrameDto[] = await fRes.json();
        setFrames(list);
        setSelectedFrameIdx(0);
      }
      if (dRes.ok) {
        const detList: DetectionDto[] = await dRes.json();
        setDetections(detList.slice(0, 30));
      }
    } catch {
      // Servisler kalkarken sessizce yeniden denenecek
    }
  }, []);

  useEffect(() => {
    loadSnapshot(selectedSensor);
  }, [selectedSensor, loadSnapshot]);

  // [ÖĞREN] Faz 8: Modül B canlı 50 birim konumlarını Go telemetry-gateway (Redis GEO) üzerinden
  // 2 saniyede bir çeker; Modül B kapalıysa MVP-1 akışını bozmaz.
  useEffect(() => {
    let active = true;
    const pollTelemetry = async () => {
      try {
        const res = await fetch(`${TELEMETRY_API}/api/telemetry/units?scenarioId=${DEFAULT_SCENARIO_ID}`);
        if (res.ok && active) {
          const data: UnitPositionDto[] = await res.json();
          if (Array.isArray(data)) setUnits(data);
        }
      } catch {
        // telemetry-gateway kapalıyken sessiz kal
      }
    };
    const loadSites = async () => {
      try {
        const [sitesRes, plansRes] = await Promise.all([
          fetch(`${SCENARIO_API}/api/scenarios/${DEFAULT_SCENARIO_ID}/sites`),
          fetch(`${SCENARIO_API}/api/scenarios/${DEFAULT_SCENARIO_ID}/plans`),
        ]);
        if (sitesRes.ok && active) {
          const data: RelaySiteDto[] = await sitesRes.json();
          if (Array.isArray(data)) setRelaySites(data);
        }
        if (plansRes.ok && active) {
          const pData: PlanDto[] = await plansRes.json();
          if (Array.isArray(pData)) setPlans(pData);
        }
      } catch {
        // scenario-svc kapalıyken sessiz kal
      }
    };
    loadSites();
    pollTelemetry();
    const timer = setInterval(pollTelemetry, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  // [ÖĞREN] SignalR WebSocket bağlantısı: alert-svc yeni alarm veya durum değişikliği
  // yayınladığında tarayıcı sayfa yenilemeden anında güncellenir (NFR-02 < 10 sn).
  useEffect(() => {
    const conn = new signalR.HubConnectionBuilder()
      .withUrl(`${ALERT_API}/hubs/alerts`)
      .withAutomaticReconnect()
      .build();

    conn.on("AlertRaised", (incoming: AlertDto) => {
      setAlerts((prev) => [incoming, ...prev.filter((a) => a.id !== incoming.id)]);
    });

    conn.on("AlertUpdated", (updated: AlertDto) => {
      setAlerts((prev) => [updated, ...prev.filter((a) => a.id !== updated.id)]);
    });

    conn.onreconnecting(() => setHubStatus("reconnecting"));
    conn.onreconnected(() => setHubStatus("connected"));
    conn.onclose(() => setHubStatus("offline"));

    conn
      .start()
      .then(() => setHubStatus("connected"))
      .catch(() => setHubStatus("offline"));

    return () => {
      conn.stop();
    };
  }, []);

  const handleAlertAction = async (id: string, action: "ack" | "resolve") => {
    setBusyAlertId(id);
    try {
      const res = await fetch(`${ALERT_API}/api/alerts/${id}/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          actor: "osman-operator",
          note: action === "ack" ? "C2 arayuzunden onaylandi" : "C2 arayuzunden kapatildi",
        }),
      });
      if (res.ok) {
        const updated: AlertDto = await res.json();
        setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      }
    } finally {
      setBusyAlertId(null);
    }
  };

  const refreshPlans = async () => {
    try {
      const res = await fetch(`${SCENARIO_API}/api/scenarios/${DEFAULT_SCENARIO_ID}/plans`);
      if (res.ok) setPlans(await res.json());
    } catch {
      // ignore
    }
  };

  const handleTriggerReplan = async () => {
    setReplanning(true);
    try {
      await fetch(`${ORCHESTRATOR_API}/api/orchestrator/replan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenarioId: DEFAULT_SCENARIO_ID,
          triggerType: "manual",
          algorithm: "ga",
          maxRelays: 3,
        }),
      });
      await refreshPlans();
    } finally {
      setReplanning(false);
    }
  };

  const handlePlanDecision = async (planId: string, action: "approve" | "reject") => {
    setBusyPlanId(planId);
    try {
      const res = await fetch(`${SCENARIO_API}/api/plans/${planId}/${action}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ actor: "osman-operator" }),
      });
      if (res.ok) {
        await refreshPlans();
      }
    } finally {
      setBusyPlanId(null);
    }
  };

  const activeAlerts = alerts.filter((a) => a.status !== "resolved");
  const activePlan = plans.find((p) => p.status === "approved") ?? null;
  const proposedPlan = plans.find((p) => p.status === "proposed") ?? null;
  const currentFrame = frames[selectedFrameIdx];

  return (
    <main>
      <header className="topbar">
        <div className="brand">
          <span>🛡️ KALKAN-SPEKTRUM C2</span>
          <span className="badge badge-info">MVP-2 · Kapalı Döngü</span>
        </div>
        <div style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
          <span className={`badge ${units.length > 0 ? "badge-ok" : "badge-info"}`}>
            🚚 Canlı Birim: {units.length}
          </span>
          <span className={`badge ${hubStatus === "connected" ? "badge-ok" : "badge-warn"}`}>
            ● SignalR: {hubStatus === "connected" ? "CANLI BAĞLI" : hubStatus === "reconnecting" ? "YENİDEN BAĞLANIYOR" : "ÇEVRİMDIŞI"}
          </span>
          <span className={`badge ${activeAlerts.length > 0 ? "badge-crit" : "badge-ok"}`}>
            Aktif Alarm: {activeAlerts.length}
          </span>
          <button className="btn" onClick={() => loadSnapshot(selectedSensor)}>
            ↻ Yenile
          </button>
        </div>
      </header>

      <section className="grid">
        {/* SOL SÜTUN: Harita + Spektrogram Görüntüleyici */}
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div className="card">
            <div className="card-title">
              <span>🗺️ Taktik Sensör Haritası ve Karıştırma Bölgeleri</span>
              <div style={{ display: "flex", gap: "6px" }}>
                {(sensors.length > 0 ? sensors.map((s) => s.code) : ["S1", "S2", "S3"]).map((code) => (
                  <button
                    key={code}
                    className={`btn ${selectedSensor === code ? "btn-active" : ""}`}
                    onClick={() => setSelectedSensor(code)}
                  >
                    {code}
                  </button>
                ))}
              </div>
            </div>
            <TacticalMap
              sensors={sensors}
              alerts={alerts}
              units={units}
              relaySites={relaySites}
              activePlan={activePlan}
              proposedPlan={proposedPlan}
              selectedSensor={selectedSensor}
              onSelectSensor={setSelectedSensor}
            />
          </div>

          <div className="card">
            <div className="card-title">
              <span>🛰️ Röle Planlama ve İnsan Onayı (Saga · Human-in-the-Loop)</span>
              <button className="btn btn-active" disabled={replanning} onClick={handleTriggerReplan}>
                {replanning ? "⏳ Saga Çalışıyor..." : "🔄 Yeniden Planla (GA)"}
              </button>
            </div>
            {plans.length === 0 ? (
              <p style={{ color: "#94a3b8", fontSize: "0.84rem" }}>
                Henüz röle planı yok. Jammer tetiklendiğinde veya &ldquo;Yeniden Planla&rdquo; butonuna bastığında Saga önerisi burada belirir.
              </p>
            ) : (
              <div className="alert-list">
                {plans.slice(0, 5).map((pl) => (
                  <div key={pl.id} className="alert-item">
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                      <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                        <span
                          className={`badge ${
                            pl.status === "approved"
                              ? "badge-ok"
                              : pl.status === "proposed"
                                ? "badge-warn"
                                : "badge-info"
                          }`}
                        >
                          {pl.status.toUpperCase()}
                        </span>
                        <span className="badge badge-info">{pl.algorithm.toUpperCase()}</span>
                        <span className="mono" style={{ fontSize: "0.73rem", color: "#94a3b8" }}>
                          Tetik: {pl.triggerType}
                        </span>
                      </div>
                      <span className="mono" style={{ fontSize: "0.72rem", color: "#94a3b8" }}>
                        {new Date(pl.createdAt).toLocaleTimeString("tr-TR")}
                      </span>
                    </div>
                    <div className="mono" style={{ fontSize: "0.76rem", marginTop: "4px" }}>
                      Tepeler: {pl.placements.map((x) => x.siteName).join(" · ") || "—"}
                    </div>
                    {pl.kpi && (
                      <div className="mono" style={{ fontSize: "0.74rem", color: "#cbd5e1", marginTop: "4px" }}>
                        Bağlı: {(pl.kpi.connectedRatio * 100).toFixed(1)}% · Gecikme: {pl.kpi.avgLatencyMs.toFixed(1)} ms · Kayıp: {pl.kpi.packetLossPct.toFixed(1)}% · Röle: {pl.kpi.relayCount} · Skor: {pl.kpi.score.toFixed(1)}
                      </div>
                    )}
                    {pl.status === "proposed" && (
                      <div style={{ display: "flex", gap: "8px", marginTop: "6px" }}>
                        <button
                          className="btn btn-ok"
                          disabled={busyPlanId === pl.id}
                          onClick={() => handlePlanDecision(pl.id, "approve")}
                        >
                          ✓ Planı Onayla (APPROVE)
                        </button>
                        <button
                          className="btn btn-warn"
                          disabled={busyPlanId === pl.id}
                          onClick={() => handlePlanDecision(pl.id, "reject")}
                        >
                          ✕ Reddet
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <div className="card-title">
              <span>📊 Canlı Spektrogram Görüntüleyici ({selectedSensor})</span>
              {frames.length > 0 && (
                <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                  <button
                    className="btn"
                    disabled={selectedFrameIdx >= frames.length - 1}
                    onClick={() => setSelectedFrameIdx((i) => Math.min(frames.length - 1, i + 1))}
                  >
                    ◀ Önceki
                  </button>
                  <span className="mono" style={{ fontSize: "0.75rem", color: "#94a3b8" }}>
                    {selectedFrameIdx + 1} / {frames.length}
                  </span>
                  <button
                    className="btn"
                    disabled={selectedFrameIdx <= 0}
                    onClick={() => setSelectedFrameIdx((i) => Math.max(0, i - 1))}
                  >
                    Sonraki ▶
                  </button>
                </div>
              )}
            </div>

            {currentFrame ? (
              <>
                <img
                  className="spec-img"
                  src={`/api/spectrogram?bucket=${encodeURIComponent(currentFrame.bucket)}&key=${encodeURIComponent(currentFrame.objectKey)}`}
                  alt={`Spektrogram ${currentFrame.sensorCode}`}
                />
                <div className="mono" style={{ display: "flex", justifyContent: "space-between", fontSize: "0.75rem", color: "#94a3b8" }}>
                  <span>
                    Bant: {(currentFrame.fStartHz / 1e6).toFixed(3)} – {(currentFrame.fEndHz / 1e6).toFixed(3)} MHz
                  </span>
                  <span>Süre: {currentFrame.durationMs} ms · {new Date(currentFrame.frameStart).toLocaleTimeString("tr-TR")}</span>
                </div>
              </>
            ) : (
              <p style={{ color: "#94a3b8", fontSize: "0.84rem" }}>
                Bu sensör için henüz spektrogram karesi bulunamadı.
              </p>
            )}
          </div>
        </div>

        {/* SAĞ SÜTUN: Canlı SignalR Alarm Paneli + YOLO/Modülasyon Tespit Tablosu */}
        <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div className="card">
            <div className="card-title">
              <span>🚨 Canlı Alarm Paneli (C# alert-svc + SignalR)</span>
              <span className="mono" style={{ fontSize: "0.75rem", color: "#94a3b8" }}>
                Toplam {alerts.length} kayıt
              </span>
            </div>

            <div className="alert-list">
              {alerts.length === 0 ? (
                <p style={{ color: "#94a3b8", fontSize: "0.84rem" }}>
                  Henüz alarm yok. Simülatörde jammer başlatıldığında 10 sn içinde burada belirir (NFR-02).
                </p>
              ) : (
                alerts.map((a) => (
                  <div
                    key={a.id}
                    className={`alert-item ${a.severity} ${a.status === "resolved" ? "resolved" : ""}`}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                      <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                        <span className={`badge ${a.severity === "critical" ? "badge-crit" : "badge-warn"}`}>
                          {a.severity.toUpperCase()}
                        </span>
                        <span className={`badge ${a.status === "resolved" ? "badge-ok" : "badge-info"}`}>
                          {a.status.toUpperCase()}
                        </span>
                      </div>
                      <span className="mono" style={{ fontSize: "0.72rem", color: "#94a3b8" }}>
                        {new Date(a.createdAt).toLocaleTimeString("tr-TR")}
                      </span>
                    </div>

                    <div style={{ fontSize: "0.84rem", fontWeight: 600 }}>{a.title}</div>
                    <div className="mono" style={{ fontSize: "0.73rem", color: "#94a3b8" }}>
                      Sensör: {a.sensorId} · {(a.fLowHz / 1e6).toFixed(3)}–{(a.fHighHz / 1e6).toFixed(3)} MHz · Kural: {a.ruleName}
                    </div>

                    {a.status !== "resolved" && (
                      <div style={{ display: "flex", gap: "8px", marginTop: "4px" }}>
                        {a.status === "open" && (
                          <button
                            className="btn btn-warn"
                            disabled={busyAlertId === a.id}
                            onClick={() => handleAlertAction(a.id, "ack")}
                          >
                            ✓ Onayla (ACK)
                          </button>
                        )}
                        <button
                          className="btn btn-ok"
                          disabled={busyAlertId === a.id}
                          onClick={() => handleAlertAction(a.id, "resolve")}
                        >
                          ✔ Kapat (RESOLVE)
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="card">
            <div className="card-title">
              <span>📡 Son Tespitler ve RF Modülasyon Sınıfları ({selectedSensor})</span>
              <span className="mono" style={{ fontSize: "0.74rem", color: "#94a3b8" }}>
                YOLO11n + modcls-v1
              </span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Etiket</th>
                    <th>Modülasyon</th>
                    <th>Bant (MHz)</th>
                    <th>Güven</th>
                  </tr>
                </thead>
                <tbody>
                  {detections.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <span className={`badge ${d.label === "signal" ? "badge-info" : "badge-crit"}`}>
                          {d.label}
                        </span>
                      </td>
                      <td className="mono">
                        {d.modulation ? (
                          <span className="badge badge-ok">
                            {d.modulation} ({Math.round((d.modulationConfidence ?? 0) * 100)}%)
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="mono">
                        {(d.fLowHz / 1e6).toFixed(3)} – {(d.fHighHz / 1e6).toFixed(3)}
                      </td>
                      <td className="mono">{(d.confidence * 100).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
    </main>
  );
}
