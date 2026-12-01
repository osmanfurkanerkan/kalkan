# classifier-svc

## Ne İş Yapar?
`detector-svc` tarafından `SIGNAL` olarak tespit edilen RF kesitlerinin modülasyon türünü (`BPSK`, `QPSK`, `16QAM`, `FM`) **senkron gRPC** (`ModulationClassifierService.Classify`) üzerinden sınıflandırır (**FR-A08**).

Karmaşık taban bandı IQ kesitinden (`complex64`) 12 fiziksel RF özniteliği (Swami-Sadler 2. ve 4. derece kümülantları, anlık genlik/frekans istatistikleri, PAPR ve spektral düzlük) çıkarır ve MinIO'dan (`kalkan-models/classifier/modcls-v1/model.onnx`) indirdiği hafif **ONNX Runtime** MLP modelini milisaniye altında çalıştırır.

## Uç Noktalar
- **gRPC (`:50052`):** `kalkan.spectrum.v1.ModulationClassifierService/Classify`
- **HTTP Gözlemlenebilirlik (`:8004`):** `/health`, `/ready`, `/metrics`

## Dayanıklılık (NFR-09)
`detector-svc` bu servisi **zaman aşımı (timeout)** ve **devre kesici (circuit breaker)** ile çağırır. `classifier-svc` devre dışı kalsa bile `detector-svc` tespitleri `modulation=""` olarak yayınlamaya kesintisiz devam eder.

## Test
```bash
make test-classifier
```
