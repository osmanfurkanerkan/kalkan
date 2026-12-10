# api-gateway (Go 1.23 — Kenar Ağ Geçidi, JWT/RBAC, Hız Sınırı, Dağıtık İzleme)

KALKAN mikroservislerinin tek giriş noktası (`:8080`, [ADR-011](../../docs/adr/ADR-011-api-gateway-secimi.md)):
- **Yönlendirme:** `/api/spectrum/**`, `/api/alerts/**`, `/api/telemetry/**`, `/api/scenarios/**`, `/api/plans/**`, `/api/orchestrator/**`
- **Kimlik & Yetki (Keycloak JWT + RBAC):** `viewer` (salt okunur) < `operator` (alarm/plan onayı, yeniden planlama) < `admin` (senaryo yönetimi)
- **Redis Hız Sınırı (Rate Limiting):** Aşırı yükte `HTTP 429 Too Many Requests`
- **W3C İzleme (`traceparent`) + `X-Correlation-Id` + Prometheus `/metrics`**
