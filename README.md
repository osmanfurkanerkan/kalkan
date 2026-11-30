# KALKAN — Spektrum Farkındalıklı Taktik Haberleşme Platformu

> **Durum:** Faz 0 (Altyapı ve Sözleşmeler) — Aktif Geliştirme

**KALKAN**, sentetik radyo spektrumu izleme (**Modül A — KALKAN-SPEKTRUM**) ile taktik haberleşme ağı ve röle yerleşimi planlamasını (**Modül B — RÖLE-İKİZ**) olay güdümlü (**event-driven**) mikroservis mimarisinde birleştiren çok dilli bir yazılım mühendisliği platformudur.

```text
ALGILA (IQ → STFT → YOLO → Jamming Tespiti)
   ──► KARAR VER (Etkilenen Birimler → Yayılım & Röle Optimizasyonu)
      ──► YENİDEN YAPILANDIR (Ağ Simülasyonu → Operatör Onayı)
```

## Teknoloji ve Çok Dilli Mimari

| Katman | Teknolojiler |
|---|---|
| **Diller** | Python, Java (Spring Boot), Go, Rust, C# (.NET) |
| **Haberleşme** | Apache Kafka (KRaft), Apicurio Schema Registry, gRPC + Protobuf, REST, SignalR |
| **Depolama** | PostgreSQL + PostGIS + TimescaleDB, Redis, MinIO (S3) |
| **Yapay Zekâ & Sinyal** | STFT/FFT, YOLO (ONNX Runtime), PyTorch, TorchSig, RadioML, OR-Tools / DEAP |
| **Gözlemlenebilirlik & Altyapı** | Docker Compose, Prometheus, Grafana, OpenTelemetry, Kubernetes (Faz 12) |

## Dokümantasyon

- **Proje Anayasası (SRS):** [docs/KALKAN_PROJE.md](docs/KALKAN_PROJE.md)
- **Mimari Karar Kayıtları (ADR):** [docs/adr/](docs/adr/)
- **Ajan Kuralları:** [AGENTS.md](AGENTS.md)

## Yerelde Çalıştırma (Faz 0)

```bash
cp .env.example .env
make up        # Yerel altyapıyı ayağa kaldırır (Faz 0 PR #2 ile aktifleşir)
make status    # Container durumlarını gösterir
make down      # Altyapıyı durdurur
```

## Etik, Lisans ve Kapsam Sınırları

- Yalnızca **açık veri, sentetik veri ve simülasyon** kullanılır.
- **Gerçek RF yayını** ve **jamming sinyali üretip yayınlama** kesinlikle kapsam dışıdır.
- Gerçek askeri protokoller, şifreleme veya gizli kurum içi veriler kullanılmaz; telsiz profilleri tamamen kurgusaldır.
- Sistem **insan döngüde (human-in-the-loop)** çalışır: hiçbir plan operatör onayı olmadan aktifleşmez.
- **Model Lisansı Notu (ADR-006):** Faz 4 nesne tespiti eğitiminde kullanılan **Ultralytics YOLO11n** bileşeni **AGPL-3.0** lisanslıdır; bu repo tamamen açık kaynak ve eğitim/araştırma amaçlıdır.
