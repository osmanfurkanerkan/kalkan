# dsp-svc

**Dil:** Python (Faz 3 — Faz 7'de Rust ile yeniden yazılıp kıyaslanacak) | **Modül:** A (KALKAN-SPEKTRUM) | **Sahibi olduğu veri:** Spektrogram görüntüleri (MinIO `kalkan-spectrograms` bucket)

## Ne yapar?
`spectrum.iq.blocks.v1` olaylarını dinler, ham IQ bloğunu MinIO'dan indirir, yapılandırılabilir **STFT/FFT + Hann pencereleme + dB ölçekleme** ile spektrogram PNG görüntüsü üretir, MinIO'ya yükler ve `spectrum.frames.v1` olayını yayınlar.

## Dinlediği olaylar
| Topic | Ne yapar |
|---|---|
| `spectrum.iq.blocks.v1` | Ham IQ bloğunu indirir ve spektrogram üretir |

## Yayınladığı olaylar
| Topic | Key | Payload | Ne zaman |
|---|---|---|---|
| `spectrum.frames.v1` | `sensor_id` | `EventEnvelope` → `SpectrogramFrameReady` | Spektrogram PNG MinIO'ya başarıyla yüklendikten hemen sonra |

## Uç Noktalar
- **HTTP (`:8002`):** `/health`, `/ready`, `/metrics` (Prometheus — NFR-10)

## Yerelde Test ve Çalıştırma
```bash
# Birim ve STFT doğruluk testleri (Python 3.12 Docker)
make test-dsp

# Canlı çok dilli uçtan uca zincir (Python -> Kafka -> Python -> Kafka -> Java -> Postgres)
make faz3-e2e
```

## Önemli Tasarım Kararları
- **Frekans ekseni (`fftshift`):** Yatay eksen soldan sağa `[f_start_hz, f_end_hz]`, dikey eksen yukarıdan aşağıya zaman sırasındadır (Faz 4 `detector-svc` ile birebir uyumlu).
- **Sıfır matplotlib bağımlılığı:** Saf NumPy + Pillow + gömülü Inferno LUT ile hem düşük RAM hem de Faz 7'de Rust'a birebir taşınabilir deterministik görüntü üretimi.
- **Manuel Offset Commit:** Kafka offset'i yalnızca MinIO yüklemesi ve `spectrum.frames.v1` yayını başarılı olduktan sonra onaylanır.
