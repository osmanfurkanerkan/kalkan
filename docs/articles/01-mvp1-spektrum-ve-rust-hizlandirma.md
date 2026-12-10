# Yazı 1 (MVP-1): 2 MS/s Radyo Akışını Mikroservislerde İşlemek — Claim-Check, YOLO11n ONNX ve Python'dan Rust'a 7.08× Hızlanma

> *KALKAN Teknik Yazı Serisi — Bölüm 1 (Modül A: KALKAN-SPEKTRUM)*

## 1. Problem: Ham Radyo Verisi Neden Kafka'yı Çökertir?
Bir yazılım tanımlı radyo (SDR) alıcısı `2 MS/s` (saniyede 2 milyon `complex64` IQ örneği) hızında spektrum dinlediğinde saniyede **16 MB** ham veri üretir. Bu ham blokları doğrudan Apache Kafka'ya basmak, broker belleğini ve 1 MB'lık varsayılan mesaj limitini dakikalar içinde zorlar.

**Çözümümüz — Claim-Check Deseni (`sensor-ingest`):**
Ham `512 KiB` IQ bloklarını S3 uyumlu **MinIO**'ya (`sensors/{sensor_id}/{session_id}/{block_id}.cf32`) yazıp, yalnızca yazma başarılı olduğunda Kafka'ya (`spectrum.iq.blocks.v1`) **~358 byte'lık Protobuf** referans zarfı bırakıyoruz. Kendi ölçümümüzde (10.000 tekrar) Protobuf, JSON'a göre **%49.5 daha küçük** ve **12.05× daha hızlı** serileşti.

## 2. Önce Ölç, Sonra Optimize Et: Python Baseline → Rust (`7.08×`)
Erken optimizasyon (premature optimization) tuzağına düşmeden önce tüm hattı **Python 3.12** ile uçtan uca kurup ölçtük:
- **Python `dsp-svc` (NumPy STFT + Pillow PNG):** 200 blok (100 MB) → `70.97 blok/sn` (`p95 = 14.50 ms`, `54.7 MiB` RAM).
- **Python `sensor-ingest`:** 3 sensör canlı gRPC akışı → `38.5 blok/sn`, `106.5 MiB` RAM.

Ardından aynı `contracts/proto/` sözleşmesini tek satır değiştirmeden bu iki servisi **Rust (`tokio`, `tonic`, `rustfft`, statik `rdkafka`)** ile yeniden yazdık:
- **Rust `dsp-svc-rs`:** **`502.37 blok/sn` (`p95 = 2.09 ms`) — 7.08× hızlanma**, **`17.77 MiB` RAM**!
- **Rust `sensor-ingest-rs`:** **`185.63 blok/sn` — 4.82× hızlanma**, **`20.22 MiB` RAM**!
- Sistemin geri kalanı (Python YOLO11n ONNX, gRPC modülasyon sınıflandırıcı, Redis anomali, Java TimescaleDB, C# Outbox + SignalR) tek satır değişmeden birebir aynı **43/43 (%100)** modülasyon ve jammer tespitlerini üretti.

## 3. Yapay Zekâ ve Dayanıklılık (PyTorch'suz ONNX + Circuit Breaker + Outbox)
- **YOLO11n (`detector-svc`):** Eğitim sonrası modeli ONNX'e (`9.96 MB`) çevirip çıkarım konteynerinden PyTorch'u tamamen çıkardık → `16.77 ms/kare`, `< 99 MiB` RAM.
- **Devre Kesici (Circuit Breaker — NFR-09):** `detector-svc`, gRPC ile `classifier-svc`'yi çağırır. Canlı kaos testinde `classifier-svc`'yi öldürdüğümüzde 3 hatadan sonra devre `OPEN` durumuna geçti, sonraki 40 çağrı milisaniye altında *fail-fast* dönerek **96/96 karenin sıfır hatayla** akmaya devam etmesini sağladı.
- **C# .NET 8 `alert-svc`:** Alarm kaydını ve `alerts.raised.v1` olayını **Transactional Outbox** ile aynı PostgreSQL işleminde tutup **SignalR WebSocket** üzerinden Next.js + Leaflet C2 arayüzüne anında itti (`134.8 MiB` RAM).

*Tüm ham benchmark verileri için:* `docs/results/faz1..faz7` raporlarına bakabilirsiniz.
