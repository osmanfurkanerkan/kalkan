# ADR-006: Nesne Tespit Modeli — Ultralytics YOLO11n

- **Tarih:** 2026-11-30
- **Durum:** Kabul edildi
- **İlgili Karar:** D-07

## Bağlam
`detector-svc` servisi, `dsp-svc` tarafından üretilen 512×256 RGB spektrogram görüntüleri üzerinde 4 sınıfta (`signal`, `wideband_noise`, `sweep`, `burst`) nesne tespiti yapacaktır. Modelin hem **NFR-04 (`mAP@0.5 ≥ 0.80`)** doğruluk hedefini sağlaması hem de düşük bellek ve hızlı çıkarım (edge/CPU uyumu) sunması gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Ultralytics YOLO (`yolo11n`) | 2.6M parametre (~10 MB ONNX), CPU/edge'de çok hızlı çıkarım, tek satır ONNX dışa aktarım, 4 net geometrik sınıfta yüksek doğruluk | AGPL-3.0 lisansı (açık kaynak portföyde sorunsuz, kapalı ticari üründe kısıtlı) |
| B. YOLOX | Apache-2.0 ticari dostu lisans | Kurulum ve Python 3.12 uyumu daha zahmetli |
| C. RT-DETR | Transformer tabanlı, karmaşık doğal sahnelerde yüksek doğruluk | ~32M parametre (~130 MB ONNX, ~12× ağır), yerel CPU ve uç cihazda yavaş |

## Karar
**A — Ultralytics `yolo11n`** seçildi. Lisans bilgisi (AGPL-3.0) proje `README.md` dosyasında açıkça belirtilecektir.

## Sonuçlar
- **Olumlu:** Dakikalar içinde yerel eğitim/deney döngüsü, küçük `.onnx` ağırlığı ve Raspberry Pi / Jetson benzeri kısıtlı donanımlarda gerçek zamanlı çıkarım.
- **Olumsuz / ödünleşim (trade-off):** Ticari kapalı kaynak bir ürüne geçişte Apache-2.0 lisanslı bir modele (ör. YOLOX) geçilmesi gerekir.
- **Ne zaman tekrar değerlendirilmeli?** ONNX Runtime soyutlaması (ADR-007) sayesinde ileride RT-DETR veya YOLOX ile doğruluk/hız kıyaslama deneyi yapılmak istendiğinde servis kodu değişmeden yalnızca `.onnx` dosyası değiştirilebilir.
