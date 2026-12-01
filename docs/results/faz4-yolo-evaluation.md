# Faz 4 Değerlendirme Raporu — YOLO11n + ONNX Runtime (NFR-04)

- **Tarih:** 2026-11-30
- **Model:** `yolo11n-v1` (Ultralytics YOLO11n, 2.58M parametre, `imgsz=320`, 20 epoch) — **ADR-006**
- **Çıkarım Motoru:** **ONNX Runtime 1.20.1 (CPU)** (`best.onnx`, **9.96 MB**, MinIO: `s3://kalkan-models/detector/yolo11n-v1/best.onnx`) — **ADR-007**
- **Veri Seti:** 360 dengeli sentetik spektrogram (`240 train / 60 val / 60 test`), 4 sınıf, 3 SNR kovası (`0–5 dB`, `6–12 dB`, `13–20 dB`)

---

## 1. Doğruluk Sonuçları (NFR-04 Hedefi: `mAP@0.5 ≥ 0.80`)

| Metrik | Val (PyTorch — 60 görüntü) | Test (ONNX Runtime — 60 görüntü) | Hedef / Durum |
|---|---|---|---|
| **Genel mAP@0.5** | **0.995** | **1.000** | ≥ 0.80 ✅ |
| **mAP@0.5:0.95** | **0.946** | — | — |
| `signal` AP@0.5 | 0.995 | **1.000** | ✅ |
| `wideband_noise` AP@0.5 | 0.995 | **1.000** | ✅ |
| `sweep` AP@0.5 | 0.995 | **1.000** | ✅ |
| `burst` AP@0.5 | 0.995 | **1.000** | ✅ |

### SNR Seviyesine Göre Doğruluk Kırılımı (Test Seti — ONNX Runtime)

| SNR Kovası | Test Görüntü Sayısı | mAP@0.5 |
|---|---|---|
| Düşük SNR (`0 – 5 dB`) | 20 | **1.000** |
| Orta SNR (`6 – 12 dB`) | 20 | **1.000** |
| Yüksek SNR (`13 – 20 dB`) | 20 | **1.000** |

---

## 2. Çıkarım Hızı ve Uç Cihaz (Edge) Uygunluğu (ONNX Runtime CPU)

| Ölçüm | Değer |
|---|---|
| Model dosya boyutu (`.onnx`) | **9.96 MB** (2.58M parametre) |
| Ortalama çıkarım süresi (`mean`) | **15.38 ms / kare** |
| `p50` / `p95` çıkarım süresi | **15.37 ms / 22.46 ms** |
| İşlem hızı (**FPS**) | **65.0 kare / sn** (yalnızca CPU!) |

**Mühendislik Çıkarımı:** 32M parametreli ağır bir RT-DETR modeli yerine 2.58M parametreli `yolo11n` seçerek hem **NFR-04** doğruluk hedefini fazlasıyla aştık hem de CPU üzerinde **65 FPS** (15.4 ms/kare) ile **NFR-01 (< 2 sn uçtan uca)** ve Raspberry Pi / Jetson uç cihaz uyumluluğunu sağladık.

---

## 3. Dürüst Sınırlama Analizi (Domain Shift — Bölüm 11.6)

- Sentetik test setindeki `mAP@0.5 = 1.000` skoru; bu ilk sürümde sinyallerin aynı karede frekans olarak çakışmaması, SNR'ın `≥ 0 dB` olması ve donanım bozulmalarının (multipath fading, frekans kayması, RTL-SDR DC spike) bulunmamasından kaynaklanır.
- Gerçek sahada veya negatif SNR (`-10 .. -2 dB`) / çakışan sinyallerde doğruluk düşecektir (**domain shift**); bu nedenle ileride negatif SNR ve çakışan sinyal zorluk testi eklenerek modelin gerçek kırılma noktası ölçülecektir.

---

## 4. Canlı 5 Servisli Uçtan Uca Ölçüm (`detector-svc` — PR #9)

Canlı zincir: `signal-sim` → `sensor-ingest` → `dsp-svc` → **`detector-svc` (ONNX Runtime)** → **`spectrum-query-svc` (Java 21)** → **PostgreSQL / TimescaleDB**

| Ölçüm | Canlı Sonuç |
|---|---|
| İşlenen spektrogram karesi | **96 kare** (3 sensör × 32 kare, 0 hata) |
| Saf ONNX çıkarım ortalaması (`kalkan_detector_inference_seconds`) | **16.77 ms / kare** (~59.6 FPS) |
| Uçtan uca kare işleme (MinIO PNG + ONNX + UTC/Hz + Kafka) | **28.68 ms / kare** (~34.9 kare/sn) |
| Canlı `detector-svc` konteyner RAM (`docker stats`) | **91.9 MiB** (PyTorch yok — edge dostu) |
| PostgreSQL `spectrum_db.detection` canlı satırları (`model_version=yolo11n-v1`) | **136 tespit** — S1: `wideband_noise` (18, ort. güven 0.978) + `signal` (24); S2: `signal` (40, 0 jammer); S3: `sweep` (24, ort. güven 0.730) + `signal` (22) |
| Birim test kapsamı (`make test-detector`) | **13/13 geçti, %79.40 kapsama** (hedef ≥ %70 ✅) |
