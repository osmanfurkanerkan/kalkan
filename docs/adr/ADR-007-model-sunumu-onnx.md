# ADR-007: Model Sunumu — Servis İçi ONNX Runtime

- **Tarih:** 2026-11-30
- **Durum:** Kabul edildi
- **İlgili Karar:** D-08

## Bağlam
Eğitilen YOLO tespit modelinin (ve Faz 5'teki modülasyon sınıflandırıcısının) `detector-svc` içinde düşük bellek tüketimi, az bağımlılık ve uç cihaz (edge) taşınabilirliğiyle çalıştırılması gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Servis içi ONNX Runtime | Hafif (~100 MB kurulum, PyTorch gerektirmez), C++ çekirdekli hızlı çıkarım, ek altyapı container'ı yok, edge cihazda doğrudan çalışır | Çoklu GPU dinamik batching (Triton kadar) gelişmiş değil |
| B. NVIDIA Triton Inference Server | GPU paylaşımı ve yüksek ölçekli dinamik batching | Ek ağır sunucu container'ı, yerel geliştirme yükü yüksek |
| C. TorchServe | PyTorch'a doğrudan bağlı | Ağır PyTorch bağımlılığı (~2 GB), taşınabilirlik düşük |

## Karar
**A — Servis içi ONNX Runtime** seçildi. Eğitilen `.onnx` dosyaları MinIO (`kalkan-models` bucket) üzerinden sürüm etiketiyle (`model_version`, FR-A11) yönetilecektir.

## Sonuçlar
- **Olumlu:** Eğitim ortamı (PyTorch/Ultralytics) ile üretim çıkarım servisi (`detector-svc` + `onnxruntime`) tamamen ayrıştırılır; konteyner boyutu ve RAM belirgin biçimde küçülür.
- **Olumsuz / ödünleşim (trade-off):** Yatay ölçekleme servis kopyası (`detector-svc` replica) artırılarak yapılır (NFR-06).
- **Ne zaman tekrar değerlendirilmeli?** Faz 12 Kubernetes aşamasında birden fazla model aynı GPU'yu paylaşmak istediğinde Triton (seçenek B) yeniden değerlendirilebilir.
