# Faz 5 Değerlendirme Raporu — Modülasyon Sınıflandırma (NFR-09) ve Jamming Anomali (NFR-05)

- **Tarih:** 2026-12-01
- **Yeni Sözleşme:** `contracts/proto/kalkan/spectrum/v1/classifier.proto` (`ModulationClassifierService.Classify`) — `buf lint && buf build` 0 hata ✅
- **Yeni Servisler:** `classifier-svc` (`:50052` gRPC / `:8004` HTTP), `anomaly-svc` (`:8005` HTTP + Redis)
- **Dayanıklılık Entegrasyonu:** `detector-svc` → `classifier-svc` zaman aşımı (`250 ms`) + 3 durumlu Devre Kesici (`CLOSED` → `OPEN` → `HALF_OPEN`)

---

## 1. Modülasyon Sınıflandırıcı (`modcls-v1` — ONNX Runtime)

12 fiziksel RF/IQ özniteliği (Swami-Sadler 2. ve 4. derece kümülantlar $|C_{20}|, |C_{40}|, |C_{41}|, C_{42}$, anlık genlik std/basıklık/PAPR, anlık frekans std/basıklık/faz-sıfır oranı, spektral düzlük) üzerinde saf NumPy ile eğitilen 1.028 parametreli MLP modeli standart ONNX opset-17 formatına aktarıldı ve `s3://kalkan-models/classifier/modcls-v1/model.onnx` konumuna yüklendi.

| Metrik | Ölçülen Sonuç |
|---|---|
| Toplam eğitim + ONNX dışa aktarım süresi | **0.83 sn** (yalnızca CPU — sıfır ısınma!) |
| Model dosya boyutu (`model.onnx`) | **4.49 KB** |
| Offline test doğruluğu (480 sinyal, SNR 0–20 dB, ±%8 kutu sapması) | **%99.79** (`BPSK: %100`, `QPSK: %100`, `16QAM: %99.15`, `FM: %100`) |
| SNR kırılımı (`0–5 dB` / `6–12 dB` / `13–20 dB`) | **%100.0 / %100.0 / %99.48** |
| Saf ONNX Runtime CPU çıkarım süresi (`mean` / `p95`) | **0.0036 ms (3.6 µs) / 0.0051 ms (5.1 µs)** |
| Canlı 7 servisli E2E doğruluk (DDC + gRPC → PostgreSQL `classification`) | **43 / 43 (%100.0)** — S1: `QPSK` (13), S2: `BPSK` (10) + `16QAM` (9), S3: `FM` (11) |

---

## 2. Jamming Anomali Motoru (`anomaly-svc` — NFR-05 Hedefi: FP < %5, FN < %10)

Redis üzerinde `anom:base:{sensorId}:{bandBucket}` kayan pencere (`window_size=4`) ve histerezis (`trigger_hits=2`, `clear_clean_frames=3`, `burst_trigger_hits=4`) kuralları ile tek karelik YOLO parazitleri elenerek kararlı jamming tespiti ve kapanışı sağlanır.

| Test / Senaryo | Yanlış Alarm (FP) | Kaçırma (FN) | NFR-05 Durumu |
|---|---|---|---|
| Altın Senaryolar (20 temiz + 10 `wideband_noise` + 10 `sweep`) | **0 / 20 (%0.0)** (< %5) | **0 / 20 (%0.0)** (< %10) | ✅ GEÇTİ |
| Canlı 7 Servisli E2E (`faz1_demo.yaml`: S1, S2, S3) | **S2 (temiz): 0 alarm** (2 izole burst filtrelendi) | **S1 (`wideband_noise`) & S3 (`sweep`): %100 yakalandı** + temizlenince `ew.jamming.cleared.v1` üretildi | ✅ GEÇTİ |

---

## 3. Canlı Kaos Testi — Devre Kesici Doğrulaması (NFR-09)

Canlı 7 servisli akış çalışırken `kalkan-classifier-svc` konteyneri kasıtlı olarak sonlandırıldı (`docker rm -f kalkan-classifier-svc`) ve ardından `signal-sim` ile 48 yeni IQ bloğu gönderildi:

| Prometheus Metriği (`detector-svc:8003/metrics`) | Değer | Anlamı |
|---|---|---|
| `kalkan_detector_classifier_calls_total{outcome="ok"}` | **43** | İlk sağlıklı turda tüm `SIGNAL` tespitleri sınıflandırıldı |
| `kalkan_detector_classifier_calls_total{outcome="error"}` | **3** | `classifier-svc` öldürülünce ilk 3 deneme hata aldı ve devre kesiciyi (`failure_threshold=3`) açtı |
| `kalkan_detector_classifier_calls_total{outcome="circuit_open"}` | **40** | Kalan 40 sinyal ağ çağrısı yapmadan (fail-fast) anında geçti |
| `kalkan_detector_frames_processed_total` | **96 / 96 (0 hata)** | `detector-svc` kesintisiz çalışmaya devam etti (**NFR-09 ✅**) |

---

## 4. Canlı Bellek ve Test Kapsamı Özeti

| Servis | Birim Test & Kapsama (≥ %70) | Canlı Konteyner RAM (`docker stats`) |
|---|---|---|
| `classifier-svc` (gRPC + ONNX) | **5/5 geçti, %80.09** | **60.85 MiB** |
| `anomaly-svc` (Kafka + Redis) | **4/4 geçti, %74.12** | **26.29 MiB** |
| `detector-svc` (+ Devre Kesici) | **16/16 geçti, %81.66** | **95.30 MiB** |
