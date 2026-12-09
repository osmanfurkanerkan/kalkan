# sensor-ingest-rs (Rust — Faz 7)

## Ne İş Yapar?
Python `sensor-ingest` servisinin **birebir aynı gRPC sözleşmesi** (`SensorIngestService.StreamIq` `:50051`) ve **Claim-Check** garantisiyle Rust (`tokio` + `tonic`) üzerinde yeniden yazılmış düşük bellekli sürümüdür.

- Sabit boyutlu (`65536` örnek = 512 KiB) `BlockAccumulator` ile akışı bloklar.
- Ham bloğu önce MinIO'ya (`kalkan-iq/sensors/{sensor_id}/{session_id}/{block_id}.cf32`) yazar; yalnızca yazma başarılı olursa Kafka `spectrum.iq.blocks.v1` olayını yayınlar.
- HTTP gözlemlenebilirlik: `:8001` (`/health`, `/ready`, `/metrics`).

## Test
```bash
make test-sensor-ingest-rs
```
