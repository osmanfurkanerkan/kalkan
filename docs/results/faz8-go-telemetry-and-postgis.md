# Faz 8 Sonuç Raporu — Go Telemetri Ağ Geçidi, PostGIS Senaryo Servisi ve 50 Hareketli Birim (Modül B Temeli)

- **Tarih:** 2026-12-09
- **Dal / PR:** `feat/faz8-module-b-foundation` (PR #13)
- **Kapsam:** `contracts/proto/kalkan/telemetry/v1/telemetry.proto`, `ADR-008`, `services/telemetry-gateway` (Go 1.23), `services/scenario-svc` (Java 21 + PostGIS + TimescaleDB + Redis Cache-Aside), `services/unit-sim` (Python 3.12), `apps/c2-ui` canlı birim & röle tepesi harita katmanı.

---

## 1. Somut Uçtan Uca Doğrulama (50 Hareketli Birim — Ankara Sektörü)

`unit-sim`, 50 taktik birimi (`2 command`, `6 relay`, `22 vehicle`, `20 infantry`) Ankara sektörü içinde (`39.88..40.00 N, 32.79..32.97 E`) 5 adım boyunca hareket ettirerek Go `telemetry-gateway` (`:8084`) servisine gönderdi:

| Kontrol | Ölçülen Sonuç | Beklenen / Durum |
|---|---|---|
| 50 birim × 5 tick HTTP toplu gönderim | **250 / 250 kabul** (`HTTP 202`, ~7 ms / 50 birim) | 0 kayıp (`PASS`) |
| Haversine ışınlanma koruması (`> 150 m/s`, `GHOST-01` 80 km / 1 sn) | **HTTP 400**, `rejected=1` | Fiziksel anomali reddedildi (`PASS`) |
| Go `telemetry-gateway` → Kafka `units.positions.v1` → Java `scenario-svc` | **251 / 251** konum kaydı (`unit_position` hypertable) | %100 teslim (`PASS`) |
| N-M `unit_radio` otomatik ilişkisi | **51 birim → 59 telsiz profili** (51 birincil + 8 yüksek güçlü röle) | N-M model doğrulandı (`PASS`) |
| Modül A → Modül B çapraz entegrasyon (`ew.jamming.detected.v1`) | **3 aktif `jamming_zone`** PostGIS 2 km poligonu olarak oluştu | Çapraz modül akışı (`PASS`) |
| Redis GEO canlı yarıçap sorgusu (`4000 m`) | **15 birim** (anlık RAM) | O(N+log M) hızlı sorgu (`PASS`) |
| PostGIS `ST_DWithin` + `ST_Distance` (`4000 m`) | **14 hareketli birim** (`INF-06` 636.4 m, `INF-13` 642.8 m...) | `9.43 ms` (`EXPLAIN ANALYZE`, `PASS`) |
| Redis Cache-Aside (`GET /api/scenarios/{id}` 2 kez) | `cache_misses=1`, `cache_hits=1` | 2. istekte DB sorgulanmadı (`PASS`) |
| İyimser Kilitleme (`PUT` `expectedVersion=0` × 2) | 1. istek **HTTP 200** (`version=1`), 2. istek **HTTP 409 Conflict** | Sessiz ezme engellendi (`PASS`) |

---

## 2. Çok Dilli Kaynak ve Bellek Karşılaştırması (5 Dil Artık Canlı!)

Faz 8 ile birlikte KALKAN'ın **5 farklı programlama dili** (Python, Java, C#, Rust, Go) canlı konteynerlerde ölçülmüş oldu:

| Servis | Dil / Runtime | Canlı RAM (`docker stats`) | Docker İmaj Boyutu | Temel Görev |
|---|---|---:|---:|---|
| **`telemetry-gateway`** | **Go 1.23 (statik Alpine)** | **10.65 MiB** | **31.4 MB** | Goroutine + channel geri basınç, Redis GEO, Kafka batch |
| `dsp-svc-rs` | Rust 1.83 (native) | 17.77 MiB | 161 MB | STFT + Inferno PNG (7.08× hızlanma) |
| `sensor-ingest-rs` | Rust 1.83 (native) | 20.22 MiB | 161 MB | gRPC akış + MinIO Claim-Check (4.82× hızlanma) |
| `anomaly-svc` | Python 3.12 | 26.80 MiB | ~240 MB | Redis kayan pencere + histerezis |
| `detector-svc` | Python 3.12 + ONNX | 98.50 MiB | ~490 MB | YOLO11n nesne tespiti + Circuit Breaker |
| `alert-svc` | C# / .NET 8 | 134.80 MiB | ~250 MB | Outbox + SignalR WebSocket + durum makinesi |
| `spectrum-query-svc` | Java 21 / Spring Boot | 220.50 MiB | ~400 MB | `spectrum_db` REST + TimescaleDB |
| **`scenario-svc`** | **Java 21 / Spring Boot** | **363.60 MiB** | **413 MB** | **PostGIS + TimescaleDB + Redis Cache-Aside + Flyway** |

### Mühendislik Değerlendirmesi (Avantaj / Dezavantaj)
- **Go (`telemetry-gateway`):** Yalnızca **10.65 MiB RAM** ve **31.4 MB** imajla 50+ birimin sürekli GPS akışını milisaniye altı gecikmeyle karşıladı; derleme süresi saniyeler sürüyor (Rust'tan çok daha hızlı geliştirme). Dezavantajı: Garbage Collector (çöp toplayıcı) nedeniyle mikrosaniye düzeyinde katı gerçek zamanlı DSP (FFT) işlerinde Rust kadar öngörülebilir değil; ancak ağ I/O ve telemetri toplama işinde mükemmel denge sunuyor.
- **Java 21 (`scenario-svc`):** **363.6 MiB** RAM tüketiyor (uç cihazlarda pahalı), fakat Flyway migration, Spring JDBC + PostGIS `ST_DWithin`, Redis Cache-Aside ve kurumsal transaction yönetimi çok olgun ve hatasız.
- **Redis GEO vs PostGIS `ST_DWithin` (İki Katmanlı Uzamsal Mimari):**
  - *Redis GEO (`:8084/api/telemetry/nearby`):* Sadece **son konumu** RAM'de tutar; C2 haritasının 2 saniyede bir 50 birimi sorgulaması için idealdir, geçmişi saklamaz.
  - *PostGIS (`:8085/api/scenarios/{id}/units/in-area`):* Hem geçmişi (`unit_position` TimescaleDB hypertable) hem karmaşık çokgenleri (`terrain_area`, `jamming_zone` `ST_Buffer`) hem de elipsoid hassasiyetinde mesafeyi (`::geography`) saklar ve sorgular.

---

## 3. Birim Testleri ve CI Durumu

- **Go (`telemetry-gateway`):** 3/3 test `PASS` (`0.086s`) — WGS84 + Haversine sıçrama, bounded channel `429` geri basınç, batch flush, Protobuf tel formatı.
- **Java 21 (`scenario-svc`):** 4/4 JUnit 5 test `PASS` (`12s`) — Cache-Aside hit/miss, Optimistic Lock `409` + cache eviction, Protobuf `UnitPositionReported` çözümleme, koordinat doğrulama.
- **Python 3.12 (`unit-sim`):** 3/3 pytest `PASS`, **%85.83 kapsama** (`NFR-15 >= %70`).
- **Next.js (`c2-ui`):** Canlı 50 birim + 6 röle tepesi harita katmanıyla üretim derlemesi `PASS` (`11.7s`).
- **CI İşleri:** 14 → **17 yeşil iş** (`telemetry-gateway-test`, `scenario-svc-test`, `unit-sim-test` eklendi).
