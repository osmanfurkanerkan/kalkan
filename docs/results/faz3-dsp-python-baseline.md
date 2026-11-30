# Faz 3 Ölçüm ve Benchmark Raporu (`dsp-svc` — Python 3.12 STFT/FFT)

- **Tarih:** 2026-11-30
- **Ortam:** macOS (Apple Silicon) + Docker Desktop (`python:3.12-slim`, NumPy 2.2.1 + Pillow 11.0.0)
- **STFT Parametreleri:** `fft_size=1024`, `hop_size=256`, `window=hann`, `db_min=-45.0`, `db_max=5.0`, `512×256 RGB PNG (Inferno LUT)`

---

## 1. Saf STFT + PNG Benchmark (200 Blok × 512 KiB = 100 MB Ham IQ)

> Bu değerler, Faz 7'de `dsp-svc` **Rust (`rustfft` + `image`)** ile yeniden yazıldığında **NFR-03 (≥ 3× hızlanma)** hedefini kanıtlamak için taban (**baseline**) olarak kullanılacaktır.

| Metrik | Python 3.12 (Ölçülen) | Faz 7 Rust Hedefi (NFR-03 ≥ 3×) |
|---|---|---|
| Toplam işlenen veri | **200 blok (100.0 MB)** | 200 blok (100.0 MB) |
| Toplam süre | **2.818 sn** | ≤ 0.94 sn |
| İşlem verimi (**Throughput**) | **70.97 blok/sn** | **≥ 213 blok/sn** |
| Ortalama süre (`mean`) | **14.09 ms / blok** | ≤ 4.7 ms / blok |
| `p50` / `p95` / `p99` | **14.05 / 14.50 / 15.09 ms** | ≤ 5.0 ms |
| Pik bellek (**Peak RSS**) | **55.4 MiB** | ≤ 25 MiB |
| Ortalama PNG boyutu | **285.4 KB** | ~285 KB |

---

## 2. Canlı Çok Dilli Zincir Doğrulaması (`make faz3-e2e`)

`signal-sim (Python)` → gRPC → `sensor-ingest (Python)` → Kafka (`spectrum.iq.blocks.v1`) → `dsp-svc (Python)` → MinIO (`kalkan-spectrograms`) + Kafka (`spectrum.frames.v1`) → `spectrum-query-svc (Java 21)` → `PostgreSQL / TimescaleDB`:

| Kontrol Noktası | Sonuç |
|---|---|
| `dsp-svc` üretilen spektrogram | **48 / 48 kare** (`S1: 16`, `S2: 16`, `S3: 16`, 0 hata) ✅ |
| Canlı STFT ortalama süresi | **14.86 ms / blok** (`0.713 sn / 48`) |
| Canlı E2E süre (MinIO oku + STFT + MinIO yaz + Kafka bas) | **31.15 ms / blok** (`1.495 sn / 48`) |
| Java `spectrum-query-svc` → `spectrum_db.spectrogram_frame` | **48 yeni satır otomatik yazıldı** (`S1: 17`, `S2: 16`, `S3: 16`) ✅ |
| Canlı RAM (`docker stats`) | `dsp-svc`: **54.7 MiB** · `sensor-ingest`: **104.9 MiB** · `spectrum-query-svc` (JVM): **318.7 MiB** |
