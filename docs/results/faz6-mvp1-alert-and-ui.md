# Faz 6 Değerlendirme Raporu — 🎯 MVP-1: `alert-svc` (C# .NET 8) + `c2-ui` (Next.js)

- **Tarih:** 2026-12-01
- **Kilometre Taşı:** **🎯 MVP-1 (Modül A — KALKAN-SPEKTRUM) %100 Tamamlandı!**
- **Yeni Sözleşme:** `contracts/proto/kalkan/alert/v1/alert.proto` (`AlertRaised`) + `alerts.raised.v1` topic'i — `buf lint && buf build` 0 hata ✅
- **Kullanılan 4 Dil Tek Zincirde:** Python (`signal-sim`, `sensor-ingest`, `dsp-svc`, `detector-svc`, `classifier-svc`, `anomaly-svc`) + Java 21 (`spectrum-query-svc`) + **C# .NET 8 (`alert-svc`)** + TypeScript / Next.js (`c2-ui`)

---

## 1. Canlı 🎯 MVP-1 Uçtan Uca Doğrulama (`make faz6-mvp1` — NFR-02 < 10 sn)

Akış: `signal-sim` → `sensor-ingest` → `dsp-svc` → `detector-svc` ↔ `classifier-svc` → `anomaly-svc` (Redis) → **`alert-svc` (C# .NET 8 + EF Core + Outbox + Redis Dedup + SignalR)** → **`c2-ui` (`http://localhost:3001`)**

| Ölçüm / Kanıt | Canlı Sonuç | Hedef / Durum |
|---|---|---|
| Jammer başlangıcı → C# `alert-svc` alarm & SignalR yayını | **~2.5 – 3.5 sn** | **NFR-02 < 10 sn ✅** |
| Üretilen alarm (`kalkan_alert_raised_total`) | **7 alarm** (yalnızca S1 & S3 — temiz S2'de **0 yanlış alarm**) | ✅ |
| Redis tekrar engelleme (`kalkan_alert_deduped_total`) | **11 tekrarlı olay** `SET NX EX` ile bastırıldı | ✅ |
| Transactional Outbox (`alert_db.outbox` → Kafka `alerts.raised.v1`) | **7 / 7 yayınlandı**, **0 hata** | ✅ |
| Durum Makinesi (`OPEN → ACKNOWLEDGED → RESOLVED`) | `ew.jamming.cleared.v1` ile otomatik `RESOLVED`; kapalı alarma `ACK` isteği **HTTP 409 Conflict** ile reddedildi | ✅ |
| `c2-ui` (`http://localhost:3001`) & MinIO PNG vekili (`/api/spectrogram`) | **HTTP 200** + canlı **211 KB Inferno PNG** (`image/png`) | ✅ |
| C# xUnit testleri (`make test-alert`) | **4/4 geçti**, **0 uyarı / 0 hata** (2.68 sn) | ✅ |

---

## 2. Çok Dilli Canlı Bellek Kıyaslaması (`docker stats` — MVP-1)

| Servis | Dil / Çalışma Zamanı | Canlı RAM | Mühendislik Notu |
|---|---|---|---|
| `anomaly-svc` | Python 3.12 (Kafka + Redis) | **26.8 MiB** | Çok hafif durumlu akış tüketicisi |
| `classifier-svc` | Python 3.12 (gRPC + ONNX 4.49 KB) | **59.1 MiB** | 3.6 µs çıkarım — uç cihaza uygun |
| `detector-svc` | Python 3.12 (ONNX YOLO11n 9.96 MB) | **98.5 MiB** | PyTorch yok — uç cihaza uygun |
| `c2-ui` | Node 20 / Next.js 14 | **130.6 MiB** | Leaflet harita + SignalR + S3 vekili |
| **`alert-svc`** | **C# / .NET 8 (CLR)** | **134.8 MiB** | **Java 21'den %37 daha az RAM!** |
| `spectrum-query-svc` | Java 21 / Spring Boot 3 (JVM) | **215.5 MiB** | Kurumsal merkez sorgu servisi |
