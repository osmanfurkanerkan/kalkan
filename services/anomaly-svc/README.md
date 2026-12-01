# anomaly-svc

## Ne İş Yapar?
`spectrum.detections.v1` topic'inden gelen `DetectionsPublished` olaylarını **durumlu akış işleme (stateful stream processing)** yöntemiyle analiz eder.

**Redis** üzerinde sensör + frekans bandı bazında kayan pencere (`anom:base:{sensorId}:{bandBucket}`) ve aktif anomali durumu (`anom:active:{sensorId}:{bandBucket}`) tutar:
- Tek karelik rastgele yanlış tespitleri **histerezis** (`trigger_hits` / `window_size`) ile eler (**NFR-05: FP < %5, FN < %10**).
- Kararlı karıştırma (jamming) tespit ettiğinde `ew.jamming.detected.v1` (**FR-A09**), ardışık temiz kareler geldiğinde `ew.jamming.cleared.v1` (**FR-A10**) yayınlar.

## Girdiler ve Çıktılar
- **Tükettiği Topic:** `spectrum.detections.v1`
- **Ürettiği Topic'ler:** `ew.jamming.detected.v1`, `ew.jamming.cleared.v1` (partition key = `sensor_id`)
- **Durum Deposu:** Redis (`REDIS_URL`)
- **HTTP Gözlemlenebilirlik (`:8005`):** `/health`, `/ready`, `/metrics`

## Test
```bash
make test-anomaly
```
