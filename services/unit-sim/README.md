# unit-sim (Python 3.12)

Ankara taktik sektöründe (`39.88..40.00 N, 32.79..32.97 E`) hareket eden **50 sentetik taktik birimi** (`command`, `relay`, `vehicle`, `infantry`) simüle eder ve konum güncellemelerini Go `telemetry-gateway` (`POST /api/telemetry/positions`) servisine akıtır.

## Çalıştırma

```bash
python -m unit_sim.main \
  --target http://localhost:8084/api/telemetry/positions \
  --scenario-id 10000000-0000-0000-0000-000000000001 \
  --units 50 \
  --ticks 5 \
  --interval 1.0
```
