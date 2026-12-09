# telemetry-gateway (Go 1.23 — Faz 8)

## Ne İş Yapar?
Sahadaki hareketli birimlerden (50+ araç, piyade timi, röle) gelen GPS konum akışını **Go goroutine + bounded channel** mimarisiyle karşılar:
- **Fiziksel Doğrulama:** Geçersiz WGS84 koordinatlarını ve imkânsız sıçramaları (Haversine hızı > `150 m/s`) reddeder.
- **Redis GEO (`GEOADD` / `GEOSEARCH`):** Her birimin son konumunu milisaniye altında sorgulanabilir biçimde Redis'te tutar (`geo:units:{scenarioId}`).
- **Toplu (Batch) Kafka Yayını:** Doğrulanmış konumları Protobuf `EventEnvelope(UnitPositionReported)` biçiminde toplu hâlde `units.positions.v1` topic'ine yazar.

## Uç Noktalar (`:8084`)
- `POST /api/telemetry/positions` — Tekil veya toplu konum bildirimi (geri basınçta HTTP 429)
- `GET /api/telemetry/units?scenarioId=...` — Senaryodaki tüm birimlerin canlı son konumları
- `GET /api/telemetry/nearby?scenarioId=...&lat=&lon=&radiusM=` — Redis GEO yarıçap sorgusu
- `GET /health`, `GET /ready`, `GET /metrics`

## Test
```bash
make test-telemetry
```
