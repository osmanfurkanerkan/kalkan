# sensor-ingest

**Dil:** Python (Faz 1 — Faz 7'de Rust ile yeniden yazılıp kıyaslanacak) | **Modül:** A (KALKAN-SPEKTRUM) | **Sahibi olduğu veri:** Ham IQ blokları (MinIO `kalkan-iq` bucket)

## Ne yapar?
`signal-sim` (veya ileride gerçek bir SDR alıcısı) tarafından gRPC client-streaming ile gönderilen ham IQ akışını sabit boyutlu bloklara böler, MinIO'ya yazar ve yalnızca yazma başarılı olursa Kafka'ya **claim-check (emanet fişi)** olayı yayınlar.

## Dinlediği olaylar
Yok (veri girişi **gRPC** `SensorIngestService.StreamIq` üzerindendir).

## Yayınladığı olaylar
| Topic | Key | Payload | Ne zaman |
|---|---|---|---|
| `spectrum.iq.blocks.v1` | `sensor_id` | `EventEnvelope` → `IqBlockStored` | Sabit boyutlu IQ bloğu MinIO'ya başarıyla yazıldıktan hemen sonra |

## API ve Uç Noktalar
- **gRPC (`:50051`):** `kalkan.spectrum.v1.SensorIngestService/StreamIq` (Client Streaming)
- **HTTP (`:8001`):** `/health`, `/ready`, `/metrics` (Prometheus)

## Yerelde Çalıştırma ve Test
```bash
# Birim testlerini Docker içinde çalıştır (Python 3.12)
make test-sensor-ingest

# İmajı derle
make build-sensor-ingest
```

## Önemli Tasarım Kararları
- **ADR-002 / ADR-003:** Protobuf + Kafka (`key = sensor_id` ile sensör bazlı sıralama garantisi)
- **Claim-Check Sırası:** MinIO yazması başarısız olursa Kafka'ya asla olay yayınlanmaz (birim testiyle kanıtlı)
- **Ölçüm Hedefi:** Faz 1 sonunda blok/sn verimi, p95 işleme süresi ve RAM kullanımı ölçülerek Faz 7 Rust geçişi için taban (baseline) oluşturulacaktır.
