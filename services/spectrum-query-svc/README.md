# spectrum-query-svc

**Dil:** Java 21 (Spring Boot 3 + Gradle) | **Modül:** A (KALKAN-SPEKTRUM) | **Sahibi olduğu veri:** `spectrum_db` (PostgreSQL + PostGIS + TimescaleDB)

## Ne yapar?
Modül A'nın **CQRS okuma modeli (read model)** servisidir: Kafka'dan gelen spektrogram, tespit ve jamming olaylarını **idempotent** biçimde `spectrum_db`'ye yazar ve arayüz için REST sorgu API'si sunar.

## Dinlediği olaylar
| Topic | Ne yapar |
|---|---|
| `spectrum.frames.v1` | Spektrogram meta verisini `spectrogram_frame` hypertable'ına yazar |
| `spectrum.detections.v1` | YOLO tespitlerini (`detection`) ve varsa modülasyon sınıfını (`classification`) kaydeder |
| `ew.jamming.detected.v1` | Jamming şüphesini `anomaly_event` + `anomaly_evidence` tablolarına kaydeder |
| `ew.jamming.cleared.v1` | İlgili `anomaly_event` kaydının `cleared_at` alanını doldurur |

## Yayınladığı olaylar
Yok (salt okuma/projeksiyon servisi).

## REST API ve Gözlemlenebilirlik
- `GET /api/sensors` — Kayıtlı sensörler ve konum bilgileri
- `GET /api/sensors/{code}/detections?from=&to=&label=` — Zaman aralığı ve etiket filtreli tespitler (FR-A12)
- `GET /api/jamming-events?active=true` — Aktif veya tüm jamming olayları
- `GET /actuator/health`, `/actuator/health/readiness`, `/actuator/prometheus` (NFR-10)

## Yerelde Test ve Çalıştırma
```bash
# JUnit 5 birim ve controller testlerini Docker içinde çalıştır (JDK kurulumu gerekmez)
make test-spectrum-query

# Faz 2 canlı uçtan uca Kafka -> Postgres -> REST idempotency testi
make faz2-e2e
```

## Önemli Tasarım Kararları
- **ADR-004:** `spectrum_db` ve `spectrum_user` ile veritabanı düzeyinde yalıtım
- **İdempotency:** `processed_event` tablosuna `INSERT ... ON CONFLICT DO NOTHING` aynı `@Transactional` içinde yapılır; aynı `event_id` ikinci kez gelirse çift kayıt oluşmaz
- **Manual Offset Commit:** Kafka offset'i yalnızca DB transaction'ı başarıyla tamamlandıktan sonra commit edilir
