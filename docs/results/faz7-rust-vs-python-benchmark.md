# Faz 7 Benchmark Raporu — Python vs Rust (`sensor-ingest` & `dsp-svc`, NFR-03)

- **Tarih:** 2026-12-09
- **Hedef (NFR-03):** `dsp-svc` Rust sürümünün Python taban ölçümüne göre **≥ 3× hızlanması** ve sistemin geri kalanına **tek satır dokunmadan** tak-çıkar (drop-in) çalışması.
- **Sözleşme:** `contracts/proto/` dosyalarına **hiç dokunulmadı**; Rust (`prost` + `tonic`), Python, Java 21 ve C# .NET 8 ile aynı Protobuf şemasını konuştu.

---

## 1. Saf STFT + Inferno PNG Benchmark'ı (`dsp-svc` vs `dsp-svc-rs`)

**Test koşulu:** 200 blok × 65.536 `complex64` örnek (**100 MB ham IQ**), 1024-noktalı Hann FFT, 256 hop, Parseval normalizasyonu, `fftshift`, `-45..+5 dB`, 256 renkli Inferno LUT, `512×256` RGB PNG — aynı donanım (Apple Silicon Docker Linux ARM64).

| Metrik | Python 3.12 (`dsp-svc`) | Rust (`dsp-svc-rs`) | Fark / Kazanç | NFR-03 |
|---|---|---|---|---|
| İşlem hızı (**blok/sn**) | `70.97 blok/sn` | **`502.37 blok/sn`** | **`7.08×` hızlı** | ≥ 3× ✅ |
| Veri verimi (**MB/sn**) | `35.49 MB/sn` | **`251.19 MB/sn`** | **`7.08×` hızlı** | ✅ |
| Ortalama süre (`mean`) | `14.09 ms / blok` | **`1.915 ms / blok`** | **`7.36×` düşük** | ✅ |
| `p50` / `p95` gecikme | `14.08 ms / 14.50 ms` | **`1.868 ms / 2.093 ms`** | **`6.93×` düşük p95** | ✅ |
| Canlı 48 blok ort. STFT+PNG | — | **`2.08 ms / blok`** (0.0999 sn toplam) | 0 hata | ✅ |
| Canlı konteyner RAM (`docker stats`) | `54.7 MiB` | **`17.77 MiB`** | **`3.08×` az RAM** | ✅ |
| Docker imaj boyutu | `490 MB` | **`161 MB`** | **%67 daha küçük** | ✅ |

---

## 2. Canlı gRPC Akış Benchmark'ı (`sensor-ingest` vs `sensor-ingest-rs`)

**Test koşulu:** `signal-sim` (`scenarios/faz1_demo.yaml`) — 3 eşzamanlı sensör (`S1`, `S2`, `S3`), toplam **3.000.000 IQ örneği (24 MB)** → 48 blok MinIO + 48 Protobuf olayı Kafka.

| Metrik | Python 3.12 (`sensor-ingest`) | Rust (`sensor-ingest-rs`) | Fark / Kazanç |
|---|---|---|---|
| 48 blok canlı akış süresi | `1.247 sn` | **`0.259 sn`** | **`4.82×` hızlı** |
| Canlı akış hızı (**blok/sn**) | `38.5 blok/sn` | **`185.63 blok/sn`** | **`4.82×` hızlı** |
| Canlı konteyner RAM (`docker stats`) | `106.5 MiB` | **`20.22 MiB`** | **`5.27×` az RAM** |
| Docker imaj boyutu | `381 MB` | **`161 MB`** | **%58 daha küçük** |

---

## 3. Tak-Çıkar (Drop-In) Uyum Kanıtı (`make faz7-rust-e2e`)

Python `sensor-ingest` ve `dsp-svc` çıkarılıp yerlerine **Rust** sürümleri takıldığında, aşağı akıştaki hiçbir servise dokunulmadan şu birebir sonuçlar alındı:
- **Rust `sensor-ingest-rs`:** 48/48 blok (3.000.000 örnek), **0 hata** (`"impl":"rust"`).
- **Rust `dsp-svc-rs`:** 48/48 Inferno PNG, **0 hata** (`"impl":"rust"`).
- **Python `detector-svc` (YOLO11n ONNX):** Rust'ın çizdiği PNG'lerden birebir aynı tespitler (**S1:** `wideband_noise: 9` + `signal: 12`, **S2:** `signal: 20` + 0 jammer, **S3:** `sweep: 12` + `signal: 11`, **0 hata**).
- **Python `classifier-svc` (ONNX):** Rust'ın MinIO'ya yazdığı ham IQ bloklarından **43/43 (%100)** doğru modülasyon (`QPSK: 13`, `BPSK: 10`, `FM: 11`, `16QAM: 9`).
- **C# `alert-svc` (.NET 8):** 3 alarm + 4 Outbox olayı sorunsuz yayınlandı.

**Mühendislik Çıkarımı:** Sadece toplam **38 MiB RAM** (20.2 + 17.8 MiB) ve **~2 ms** STFT gecikmesiyle, bu iki Rust servisi doğrudan Raspberry Pi / Jetson / İHA görev bilgisayarı gibi uç cihazlarda (edge) çalışmaya hazırdır.
