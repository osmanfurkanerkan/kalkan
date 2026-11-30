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
