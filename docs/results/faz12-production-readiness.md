# Faz 12 Sonuç Raporu — Üretime Hazırlık (API Gateway, Keycloak, Kubernetes/Helm, Gözlemlenebilirlik, k6 Yük & NFR-07 Kaos)

- **Tarih:** 2026-12-10
- **Dal / PR:** `feat/faz12-production-readiness` (PR #17)
- **Karar:** [ADR-011 (D-03: Go 1.23 Kenar API Gateway + Keycloak Realm + K8s Ingress)](../adr/ADR-011-api-gateway-secimi.md)

---

## 1. Canlı Güvenlik (JWT/RBAC) ve k6 Yük Testi Sonuçları

Go `api-gateway` (`:8080`, `JWT + Redis Rate Limit + W3C traceparent`) arkasında `scenario-svc` (Java 21 + Redis Cache-Aside) ve `telemetry-gateway` (Go + Redis GEO) çalıştırılarak gerçek `grafana/k6:0.55.2` ile **20 eşzamanlı sanal kullanıcı (VU) × 10 saniye** yük uygulandı:

| Ölçüm / Kontrol | Gerçek Sonuç | Hedef / Durum |
|---|---|---|
| Token olmadan `GET /api/scenarios/{id}` | **`HTTP 401 Unauthorized`** | Yetkisiz erişim engellendi (`PASS`) |
| `viewer` rolü `GET /api/scenarios/{id}` | **`HTTP 200 OK`** + `Traceparent` + `X-Correlation-Id` + `X-Ratelimit-Remaining` | Salt okunur + izleme aktif (`PASS`) |
| `viewer` rolü `POST /api/plans/123/approve` | **`HTTP 403 Forbidden`** (`operator` rolü gerekir) | RBAC hiyerarşisi doğrulandı (`PASS`) |
| **k6 Toplam İstek & Verim (20 VU × 10 sn)** | **7,404 istek (`737.18 req/sn`)** | Yüksek eşzamanlılık (`PASS`) |
| **k6 Hata Oranı & Check Başarısı** | **`0.00%` hata (`0 / 7,404`)**, **`%100.0` check (`14,808 / 14,808`)** | Hedef `< %1` (`PASS`) |
| **k6 Gecikme Dağılımı (`http_req_duration`)** | `avg = 1.76 ms` · `med = 1.21 ms` · **`p95 = 4.80 ms`** · `max = 29.91 ms` | Hedef `p95 < 150 ms` (**31× hızlı**, `PASS`) |
| **`api-gateway` Kaynak Kullanımı (7,407 istek sonrası)** | **Canlı RAM: `13.57 MiB`** · **Docker İmajı: `29.3 MB`** | JVM Gateway'den ~20× hafif (`PASS`) |

---

## 2. Canlı Kaos Testi — NFR-07 (Servis Ölünce Sıfır Veri Kaybı)

`tools/chaos/test_resilience_nfr07.sh` ile `kalkan-scenario-svc` akış ortasında **`docker kill` (`SIGKILL`)** ile sert biçimde öldürüldü:

| Adım | Gözlenen Durum |
|---|---|
| Başlangıç (`scenario_db.unit_position`) | `251` satır |
| Adım 1: `scenario-svc` ayaktayken +10 konum | `261` satır (`accepted=10`) |
| Adım 2–3: **`docker kill kalkan-scenario-svc`** → ölüyken +20 konum | Go `telemetry-gateway` `20/20` kabul etti, Kafka `units.positions.v1` tamponladı |
| Adım 4–5: `docker start kalkan-scenario-svc` → Kafka kurtarma | **44 sn** sonra rebalance tamamlandı (`offset=261`'den devam!) → **`281` satır (`+30/30 = %0 veri kaybı`, NFR-07 `PASS`!)** |

> **Gerçek Mühendislik Bulgusu (Kafka `session.timeout.ms`):** `SIGKILL` ile aniden ölen tüketici broker'a `LeaveGroup` gönderemediği için Kafka varsayılan `session.timeout.ms = 45 sn` dolana kadar partition'ı eski üyede tuttu; süre dolunca yeni ayağa kalkan `scenario-svc` kaldığı offset'ten (`261`) devam edip tek bir mesaj bile kaybetmeden `281`'e ulaştı! Üretimde daha hızlı kurtarma için `session.timeout.ms=10000` + `heartbeat.interval.ms=3000` ayarlanır.

---

## 3. Kubernetes Helm Chart, Keycloak ve Gözlemlenebilirlik

- **Helm v3 Chart (`deploy/helm/kalkan/`):** `helm lint` → **0 hata**; `helm template` → **36 Kubernetes kaynağı** (`1 ConfigMap`, `15 Deployment`, `15 Service`, `4 HorizontalPodAutoscaler`, `1 Ingress`).
- **Keycloak Realm (`deploy/keycloak/kalkan-realm.json`):** `kalkan` realm'i, `viewer` / `operator` / `admin` rolleri, `kalkan-c2` ve `kalkan-gateway` istemcileri + `deploy/compose/docker-compose.prod-extras.yml` (Keycloak 26 + Jaeger OTLP + Loki).
- **Prometheus + Grafana:** Tüm KALKAN servisleri `prometheus.yml` hedeflerine eklendi; 4 panelli `kalkan-overview.json` Grafana panosu otomatik provision edildi.
- **CI:** 21 → **23 otomatik kontrol** (`api-gateway-test` Go 1.23 + `helm-chart-lint` Helm v3.16.3).
