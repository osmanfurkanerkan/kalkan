# Faz 2 Doğrulama ve Ölçüm Raporu (`spectrum-query-svc` — Java 21 / Spring Boot 3)

- **Tarih:** 2026-11-29
- **Ortam:** macOS (Apple Silicon) + Docker Desktop (`eclipse-temurin:21-jre-alpine`, PostgreSQL 16 + PostGIS 3.7 + TimescaleDB 2.32, Kafka 3.9 KRaft)

---

## 1. Canlı İdempotency (Tekrar Engelleme) Kanıtı (NFR-08)

`tools/e2e/emit_faz2_events.py` ile Kafka'ya **5 mesaj** gönderildi (**3 benzersiz olay + 2 adet bilerek aynı `event_id`'li kopya mesaj**):

| Kontrol Noktası | Beklenen | Gerçek Ölçülen | Sonuç |
|---|---|---|---|
| `kalkan_spectrum_query_events_processed_total` | `3.0` | **`3.0`** | ✅ |
| `kalkan_spectrum_query_events_duplicate_total` | `2.0` | **`2.0`** | ✅ |
| `processed_event` tablosu satır sayısı | `3` | **`3`** | ✅ |
| `detection` hypertable satır sayısı | `2` (4 değil) | **`2`** | ✅ |
| `classification` satır sayısı | `1` (`QPSK`) | **`1`** | ✅ |
| `anomaly_event` satır sayısı | `1` (2 değil) | **`1`** | ✅ |

---

## 2. PostgreSQL + TimescaleDB `EXPLAIN ANALYZE` Sorgu Planı (FR-A12)

Sorgu: *"Son 10 dakikada S1 sensörüne ait tespitler (zamana göre azalan)"*

```text
Index Scan using sensor_code_key on sensor s (actual time=0.003..0.003 rows=1)
Index Scan using _hyper_2_1_chunk_idx_detection_sensor_time on _hyper_2_1_chunk d (actual time=0.010..0.010 rows=2)
Planning Time: 0.596 ms
Execution Time: 0.035 ms
```

**Gözlem:** PostgreSQL hem TimescaleDB zaman dilimini (`_hyper_2_1_chunk`) hem de bileşik index'imizi (`idx_detection_sensor_time`) doğrudan kullandı (tam tablo taraması / `Seq Scan` yok).

---

## 3. Çok Dilli Bellek (RAM) Karşılaştırma Tablomuz (Canlı `docker stats`)

| Servis / Bileşen | Dil / Çalışma Zamanı | Ölçülen RAM | Konumlandırma Çıkarımı |
|---|---|---|---|
| `kalkan-spectrum-query-svc` | **Java 21 (Spring Boot 3 / JVM)** | **220.5 MiB** | Merkez sunucu (I/O ve sorgu odaklı) — edge cihaz için ağır |
| `kalkan-sensor-ingest` (Faz 1) | **Python 3.12** | **106.5 MiB** | Faz 7'de Rust ile karşılaştırılacak taban değer |
| `kalkan-prometheus` | **Go** | **29.7 MiB** | Düşük bellekli statik binary — edge dostu |
| `kalkan-redis` | **C** | **17.4 MiB** | Minimum ayak izi |
