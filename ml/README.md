# KALKAN ML Hattı (Faz 4 — YOLO11n Spektrogram Tespiti)

Bu klasör; eğitim verisi üretimini, `yolo11n` model eğitimini, `.onnx` dışa aktarımını ve **ONNX Runtime** ile **mAP@0.5 / SNR kırılım** değerlendirmesini içerir.

> **Train/Serve Parity (Eğitim-Üretim Tutarlılığı):** Veri üreteci doğrudan `services/signal-sim` dalga biçimlerini ve `services/dsp-svc` STFT + Inferno LUT motorunu kullanır; böylece model tam olarak üretimde göreceği spektrogramlarla eğitilir.

## Sınıflar (`contracts/proto/kalkan/spectrum/v1/spectrum.proto` ile birebir)
| Sınıf ID | Etiket | Açıklama |
|---|---|---|
| `0` | `signal` | Dar bant haberleşme sinyali (BPSK, QPSK, 16QAM, FM) |
| `1` | `wideband_noise` | Geniş bant gürültü jammer adayı |
| `2` | `sweep` | Frekans tarayan (chirp) jammer adayı |
| `3` | `burst` | Kısa süreli darbe / patlama sinyali |

## Komutlar
```bash
# Birim testleri (kutu dönüşümü, IoU, AP@0.5)
make test-ml

# Tam Faz 4 eğitim + ONNX export + mAP@0.5 değerlendirme hattı
make ml-train-eval
```
