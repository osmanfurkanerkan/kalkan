# 🛡️ KALKAN — Spektrum Farkındalıklı Taktik Haberleşme ve Röle Planlama Platformu

[![CI](https://github.com/osmanfurkanerkan/kalkan/actions/workflows/ci.yml/badge.svg)](https://github.com/osmanfurkanerkan/kalkan/actions/workflows/ci.yml)
![Languages](https://img.shields.io/badge/Languages-Rust%20%7C%20Go%20%7C%20Java%2021%20%7C%20C%23%20.NET%208%20%7C%20Python%203.12%20%7C%20TypeScript-0f172a)
![Status](https://img.shields.io/badge/Status-Faz%200--13%20Tamamland%C4%B1%20(MVP--1%20%2B%20MVP--2)-15803d)

**KALKAN**, sentetik radyo spektrumu izleme (**Modül A — KALKAN-SPEKTRUM**) ile taktik haberleşme ağı ve röle yerleşimi planlamasını (**Modül B — RÖLE-İKİZ**) tek bir olay güdümlü (**event-driven**) ve **insan onaylı (human-in-the-loop)** kapalı döngüde birleştiren, **5 farklı programlama diliyle** (Rust, Go, Java 21, C# .NET 8, Python 3.12 + Next.js/TypeScript) geliştirilmiş ve uçtan uca ölçülmüş bir mikroservis platformudur.

```text
ALGILA (IQ Akışı → STFT Spektrogram → YOLO11n → Modülasyon → Jamming Tespiti)
   ──► KARAR VER (50 Hareketli Birim → PostGIS → Radyo Fiziği → Greedy/GA/PPO Optimizasyon)
      ──► YENİDEN YAPILANDIR (NetworkX Ağ Simülasyonu → Saga → Operatör Onayı)
```

---

## 1. Uçtan Uca Sistem Mimarisi

```mermaid
flowchart LR
    subgraph Edge["Kenar & Simülasyon"]
        SIG[signal-sim<br/>Python IQ] -->|gRPC stream| ING[sensor-ingest-rs<br/>Rust 20 MiB]
        UNIT[unit-sim<br/>50 Hareketli Birim] -->|HTTP batch| TGW[telemetry-gateway<br/>Go 10.6 MiB]
    end

    subgraph ModA["Modül A — KALKAN-SPEKTRUM (Göz)"]
        ING -->|Claim-Check .cf32| MINIO[(MinIO S3)]
        ING -->|Kafka Protobuf| DSP[dsp-svc-rs<br/>Rust 17.8 MiB<br/>7.08x hızlı]
        DSP --> DET[detector-svc<br/>Python ONNX YOLO11n]
        DET <-->|gRPC + Circuit Breaker| CLS[classifier-svc<br/>ONNX MLP 4.5 KB]
        DET --> ANO[anomaly-svc<br/>Redis Histerezis]
        DET --> SQ[spectrum-query-svc<br/>Java 21 TimescaleDB]
        ANO -->|ew.jamming.detected.v1| ALT[alert-svc<br/>C# .NET 8 Outbox + SignalR]
    end

    subgraph ModB["Modül B — RÖLE-İKİZ (Beyin)"]
        TGW --> REDIS[(Redis GEO + Cache + Lock)]
        TGW -->|units.positions.v1| SCN[scenario-svc<br/>Java 21 PostGIS + Cache-Aside]
        ANO -->|ew.jamming.detected.v1| ORCH[mission-orchestrator<br/>Java 21 Saga + Redis Lock]
        ORCH --> SCN
        ORCH --> PROP[propagation-svc<br/>FSPL + DEM Knife-Edge + SINR]
        ORCH --> OPT[optimizer-svc<br/>Random / Greedy / GA / PPO RL]
        ORCH --> NET[netsim-svc<br/>NetworkX Multi-Hop KPI]
    end

    subgraph Access["Güvenli Giriş & Komuta Kontrol"]
        GW[api-gateway<br/>Go 13.6 MiB<br/>JWT RBAC + Rate Limit + Trace]
        KC[Keycloak Realm<br/>viewer/operator/admin]
        UI[c2-ui<br/>Next.js 14 + Leaflet + SignalR]
        UI <--> GW
        GW <--> SQ & ALT & TGW & SCN & ORCH
        KC -.-> GW
    end
```

---

## 2. "Her Servis Neden Bu Dilde?" — Canlı Ölçüm ve Bellek Tablosu

Her dil keyfi olarak değil, gerçek sistem darboğazı ve çalışma zamanı karakteristiğine göre konumlandırıldı; tüm değerler yerel Docker konteynerlerinde (`docker stats` & canlı benchmark) ölçüldü:

| Servis | Dil / Runtime | Canlı RAM | Docker İmajı | Neden Bu Dil? (Avantaj / Dezavantaj) |
|---|---|---:|---:|---|
| **`telemetry-gateway`** | **Go 1.23** (statik Alpine) | **10.65 MiB** | **31.4 MB** | Goroutine + bounded channel geri basınç (`429`) ile en hafif yüksek eşzamanlı ağ servisi. |
| **`api-gateway`** | **Go 1.23** (statik Alpine) | **13.57 MiB** | **29.3 MB** | JVM Gateway'den ~20× hafif; **737 req/sn**, `p95 = 4.80 ms` (JWT + Redis rate limit + W3C `traceparent`). |
| **`dsp-svc-rs`** | **Rust 1.83** (native) | **17.77 MiB** | **161 MB** | Sıfır GC duraklaması + `rustfft`; Python'a göre **7.08× daha hızlı** (`502.4 blok/sn`), uç cihaz (RPi/İHA) hazır! |
| **`sensor-ingest-rs`** | **Rust 1.83** (native) | **20.22 MiB** | **161 MB** | `tonic` gRPC + saf-Rust AWS SigV4 MinIO; Python'a göre **4.82× hızlı** ve **5.27× daha az RAM**. |
| **`anomaly-svc`** | **Python 3.12** | **26.80 MiB** | ~240 MB | Hızlı kural & Redis kayan pencere histerezis prototiplemesi (**%0 FP / %0 FN**). |
| **`propagation-svc`** | **Python 3.12 + NumPy** | **45.54 MiB** | 332 MB | NumPy vektörleştirilmiş FSPL + sentetik Ankara DEM + ITU-R P.526 Knife-Edge kırınım + Jammer SINR. |
| **`optimizer-svc`** | **Python 3.12 + NumPy** | **49.60 MiB** | 251 MB | Random, Greedy, Genetik Algoritma (GA) ve sıfırdan saf-NumPy **PPO (RL, `6.5 KB`)** ajanları. |
| **`netsim-svc`** | **Python 3.12 + NetworkX** | **55.66 MiB** | 272 MB | Çok-sekmeli (multi-hop) Dijkstra gecikme + SINR/ARQ paket kaybı simülatörü (`11–15 ms`). |
| **`classifier-svc`** | **Python 3.12 + ONNX** | **59.10 MiB** | ~310 MB | PyTorch'suz ONNX Runtime gRPC servisi (`modcls-v1`, `4.5 KB`, **`3.6 µs`** çıkarım, **%100** canlı doğruluk). |
| **`detector-svc`** | **Python 3.12 + ONNX** | **98.50 MiB** | ~490 MB | PyTorch'suz YOLO11n ONNX Runtime (`16.77 ms/kare`) + DDC + 3-durumlu **Circuit Breaker**. |
| **`alert-svc`** | **C# / .NET 8** | **134.80 MiB** | ~250 MB | EF Core + Transactional Outbox + Redis dedup + yerleşik **SignalR WebSocket** (Java'dan %37 az RAM). |
| **`c2-ui`** | **Next.js 14 / TypeScript** | **130.60 MiB** | ~200 MB | Leaflet taktik harita (sensörler, 50 canlı birim, aktif vs önerilen röleler), canlı spektrogram & SignalR. |
| **`spectrum-query-svc`** | **Java 21 / Spring Boot** | **220.50 MiB** | ~400 MB | CQRS okuma servisi, Flyway (10 tablo), idempotent Kafka tüketici, TimescaleDB (`0.035 ms` chunk scan). |
| **`mission-orchestrator`** | **Java 21 / Spring Boot** | **297.10 MiB** | 413 MB | Orkestrasyon **Saga** durum makinesi (`orchestrator_db`) + **Redis dağıtık kilidi** (5 servis = **`54 ms`**). |
| **`scenario-svc`** | **Java 21 / Spring Boot** | **361.80 MiB** | 413 MB | 11 tablolu PostGIS + TimescaleDB ana kayıt defteri, `ST_DWithin`, Redis Cache-Aside, Optimistic Lock (`409`). |

---

## 3. Tüm Ölçümler ve Benchmark Özeti (`docs/results/`)

> **İlke:** "Daha hızlı" veya "daha güvenli" iddiası yerine her fazda somut deney, canlı ölçüm ve tekrarlanabilir rapor üretildi.

| Faz | Deney / NFR Hedefi | Ölçülen Gerçek Sonuç | Rapor |
|---|---|---|---|
| **Faz 1** | Serileştirme (Protobuf vs JSON, 10k tekrar) | **%49.5 daha küçük** (`358 B` vs `709 B`), **12.05× hızlı** (`0.16 µs` vs `1.90 µs`) | [faz1](docs/results/faz1-baseline-and-serialization.md) |
| **Faz 2** | Idempotent Kafka + TimescaleDB | Çift mesajda 0 tekrar kayıt (`ON CONFLICT DO NOTHING`), chunk index **`0.035 ms`** | [faz2](docs/results/faz2-java-query-and-db.md) |
| **Faz 3** | Python STFT + PNG Baseline (200 blok) | `70.97 blok/sn` (`mean = 14.09 ms`, `p95 = 14.50 ms`, `54.7 MiB` RAM) | [faz3](docs/results/faz3-dsp-python-baseline.md) |
| **Faz 4** | YOLO11n Spektrogram Tespiti (NFR-04) | Test `mAP@0.5 = 1.000`, ONNX `9.96 MB`, canlı çıkarım **`16.77 ms/kare`** | [faz4](docs/results/faz4-yolo-evaluation.md) |
| **Faz 5** | Modülasyon + Devre Kesici + Anomali | **43/43 (%100)** canlı doğruluk, **%0 FP / %0 FN** (NFR-05), NFR-09 kaos testi `96/96` sıfır hata | [faz5](docs/results/faz5-classifier-and-anomaly.md) |
| **Faz 6** | 🎯 **MVP-1:** C# Outbox + SignalR + C2 UI | 7/7 Outbox teslim, anlık WebSocket alarm (`< 10 sn`, NFR-02), canlı spektrogram | [faz6](docs/results/faz6-mvp1-alert-and-ui.md) |
| **Faz 7** | **Rust vs Python (NFR-03 `>= 3×`)** | STFT **7.08× hızlı** (`502.37 blok/sn`, `p95 = 2.09 ms`), Ingest **4.82× hızlı**, toplam **`38 MiB` RAM** | [faz7](docs/results/faz7-rust-vs-python-benchmark.md) |
| **Faz 8** | Go Telemetri + PostGIS + Cache-Aside | Go **`10.65 MiB`**, Haversine ışınlanma reddi (`400`), `ST_DWithin` **`9.43 ms`**, Optimistic Lock **`409`** | [faz8](docs/results/faz8-go-telemetry-and-postgis.md) |
| **Faz 9** | Radyo Fiziği + 3 Algoritma Benchmark | Temiz: `%65.9 → %98.0`, Merkez Jammer: **2.41×**, Çift Jammer: **2.27×** (daha az röleyle!) | [faz9](docs/results/faz9-propagation-and-optimizer.md) |
| **Faz 10** | 🎯 **MVP-2:** Kapalı Döngü Saga + Onay | 5 servisli Saga **`54 ms`**, onayda eski plan otomatik `superseded` + Outbox, hata telafisi `FAILED` | [faz10](docs/results/faz10-mvp2-closed-loop-saga.md) |
| **Faz 11** | Pekiştirmeli Öğrenme (Saf NumPy PPO) | `0.605 sn` CPU eğitimi (`6.5 KB`), Set Cover tuzağında **%100** (Greedy %77.8), GA'dan **14.8× hızlı** | [faz11](docs/results/faz11-rl-ppo-comparison.md) |
| **Faz 12** | **k6 Yük + NFR-07 Kaos + K8s Helm** | **`737.2 req/sn`**, **`%0` hata**, **`p95 = 4.80 ms`**, `docker kill` sonrası **0 veri kaybı**, **36 K8s kaynağı** | [faz12](docs/results/faz12-production-readiness.md) |

---

## 4. Hızlı Başlangıç ve Demo Komutları

Gereksinim: **Docker Desktop** ve `make`.

```bash
# 1) Ortam dosyasını hazırla ve yerel altyapıyı başlat (Kafka KRaft, Postgres/PostGIS/TimescaleDB, Redis, MinIO, Prometheus, Grafana)
cp .env.example .env
make up

# 2) Sözleşme ve Helm doğrulamaları
make proto-check          # Buf Protobuf lint & build
make helm-lint            # Kubernetes Helm v3 chart doğrulaması (36 kaynak)

# 3) Demo A — MVP-1 Modül A (Canlı Spektrum + YOLO + C# SignalR + C2 UI :3001)
make faz6-mvp1            # veya Rust motoruyla: make faz7-rust-e2e

# 4) Demo B — MVP-2 Kapalı Döngü (Go Telemetri + PostGIS + Radyo Fiziği + GA/PPO + NetworkX + Java Saga)
make faz10-mvp2

# 5) Benchmark & Kaos Testleri
make bench-dsp-rs         # Saf Rust STFT + PNG benchmark'ı (502 blok/sn)
make faz9-bench           # 4 Senaryo x 4 Algoritma (Random, Greedy, GA, PPO RL)
make chaos-nfr07          # scenario-svc SIGKILL sonrası 0 veri kaybı kanıtı

# 6) Kapatma
make down
```

---

## 5. Mimari Karar Kayıtları (ADR) ve Teknik Yazılar

- **Proje Anayasası (SRS):** [docs/KALKAN_PROJE.md](docs/KALKAN_PROJE.md)
- **Mimari Karar Kayıtları (11 ADR):** [docs/adr/](docs/adr/) — Monorepo (`ADR-001`), Kafka KRaft (`ADR-002`), Protobuf + Apicurio (`ADR-003`), DB İzolasyonu (`ADR-004`), `AGENTS.md` (`ADR-005`), YOLO11n (`ADR-006`), ONNX Runtime (`ADR-007`), `plan_kpi` Ayrımı (`ADR-008`), Radyo Fiziği (`ADR-009`), NetworkX → ns-3 (`ADR-010`), Go API Gateway (`ADR-011`).
- **Teknik Yazı Taslakları:**
  1. [Yazı 1 — MVP-1: Spektrum Hattı, Claim-Check, YOLO ONNX ve Python'dan Rust'a 7.08× Hızlanma](docs/articles/01-mvp1-spektrum-ve-rust-hizlandirma.md)
  2. [Yazı 2 — MVP-2: Go Telemetri, PostGIS, Saf NumPy PPO (RL), Java Saga ve Kaos Mühendisliği](docs/articles/02-mvp2-kapali-dongu-saga-ve-rl.md)
- **CI/CD:** GitHub Actions üzerinde her PR'da **23 otomatik kontrol** (Gitleaks gizli bilgi taraması, Buf Protobuf, Rust `cargo test`, Go `go test`, Java Gradle JUnit 5, C# xUnit, Python `pytest >= %70`, Next.js build, Kubernetes `helm lint`).

---

## 6. Bilinen Sınırlamalar (Dürüst Mühendislik)

Her gerçek mühendislik sisteminin sınırları vardır; KALKAN'ın bilinçli tasarım sınırları şunlardır:
1. **Sentetik RF ve Arazi Modeli:** `signal-sim` ve `propagation-svc` sentetik IQ verisi ve Gaussian tepe tabanlı sentetik Ankara DEM kullanır; kentsel binalardan çoklu yansıma (multipath ray-tracing) modellemez. Aynı HTTP/gRPC sözleşmesinin arkasına gerçek SDR/SRTM veya Sionna RT takılabilir.
2. **Ağ Simülasyonu Katmanı (ADR-010):** `netsim-svc` çok-sekmeli gecikme ve SINR/ARQ paket kaybını NetworkX ile milisaniyede hesaplar; IEEE 802.11 / TDMA MAC katmanı çarpışma (contention) ayrıntılarını paket başlığı düzeyinde simüle etmez.
3. **RL (PPO) Dağılım Kayması:** Faz 11'de ölçüldüğü üzere `ppo` ajanı Set Cover tuzağında %100'ü 14.8× hızlı bulsa da ağır çift-jammer (`S3`) senaryosunda erken `STOP` kararında 1 ek röle harcadı (`39.14` vs `42.64`). Üretimde `Greedy` + `PPO` hibrit seçimi önerilir.
4. **Yerel Tek Broker & Tek Postgres (ADR-004):** Yerel geliştirme RAM tasarrufu için tek Kafka KRaft broker ve yetki izole (`REVOKE CONNECT FROM PUBLIC`) 4 veritabanlı tek Postgres kullanılır; üretimde çok-broker Kafka ve fiziksel olarak ayrılmış DB pod'larına geçilmelidir.
5. **Kimlik Doğrulama & mTLS:** Yerel benchmark'larda `api-gateway` HS256 JWT doğrulamasıyla test edilmiştir; üretimde Keycloak RS256 JWKS rotasyonu ve servisler arası mTLS (Istio/Linkerd) etkinleştirilmelidir.

---

## 7. Etik, Lisans ve Kapsam Sınırları

- Yalnızca **açık veri, sentetik veri ve simülasyon** kullanılır.
- **Gerçek RF yayını**, **jamming sinyali üretip donanıma gönderme**, hedefleme ve gerçek askeri/gizli protokoller kesinlikle kapsam dışıdır.
- Sistem **insan döngüde (human-in-the-loop)** çalışır: hiçbir röle yerleşimi planı operatör onayı olmadan aktifleşmez.
- **Model Lisansı (ADR-006):** Faz 4 nesne tespiti eğitiminde kullanılan **Ultralytics YOLO11n** bileşeni **AGPL-3.0** lisanslıdır; bu proje açık kaynak ve eğitim/araştırma amaçlıdır.
