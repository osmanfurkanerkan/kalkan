# Faz 1 Ölçüm ve Benchmark Raporu

- **Tarih:** 2026-11-29
- **Ortam:** macOS (Apple Silicon) + Docker Desktop (`python:3.12-slim` konteynerleri, tek düğümlü Kafka KRaft + MinIO)
- **Senaryo:** `scenarios/faz1_demo.yaml` (3 eşzamanlı sensör `S1/S2/S3`, 250 kS/s, 4.0 sn = 3.000.000 IQ örneği = 24 MB ham veri)

---

## 1. `sensor-ingest` (Python 3.12) Faz 1 Taban Ölçümü (Baseline)

> Bu ölçümler, Faz 7'de `sensor-ingest` Rust ile yeniden yazıldığında "önce / sonra" kıyaslaması için temel (**baseline**) olarak kullanılacaktır.

| Metrik | Ölçülen Değer (Python 3.12) | Ölçüm Yöntemi |
|---|---|---|
| Toplam depolanan blok | **48 blok** (16 × 3 sensör, 512 KiB/blok) | MinIO `kalkan-iq` nesne sayısı |
| Kafka'ya ulaşan olay | **48 mesaj** (Partition 0: 16, Partition 2: 32; 0 kayıp) | `kafka-get-offsets.sh` (`spectrum.iq.blocks.v1`) |
| Toplam süre (3 sensör eşzamanlı) | **1.247 sn** | `signal-sim` duvar saati ölçümü |
| Uçtan uca verim (Throughput) | **38.5 blok/sn** (~19.2 MB/sn) | `total_blocks / total_elapsed_sec` |
| Ortalama blok yazma süresi (MinIO + Kafka) | **75.2 ms/blok** (toplam 3.608 sn / 48 blok, paralel) | Prometheus `kalkan_ingest_block_persist_seconds` |
| Konteyner bellek kullanımı (RSS) | **106.5 MiB** | `docker stats --no-stream kalkan-sensor-ingest` |

**Gözlem:**
- `key = sensor_id` anahtarlamasıyla 3 sensörün her birinin 16 bloğu kendi partition'ında sırayla toplandı (16 + 32 = 48).
- Blok başına `flush()` senkron çağrısı yapıldığı için yüksek hacimde (Faz 7 Rust geçişinde) asenkron batching + sıfır-kopya tamponlama ile belirgin hız ve RAM iyileştirmesi beklenmektedir.

---

## 2. ADR-003 Doğrulaması: Protobuf vs. JSON Serileştirme Benchmark'ı

`tools/benchmarks/proto_vs_json_bench.py` ile aynı `EventEnvelope + IqBlockStored` olayı **10.000 kez** iki biçimde serileştirilip geri çözüldü:

| Ölçüm | Protobuf (İkili) | JSON (Metin) | Fark / Kazanım |
|---|---|---|---|
| **Mesaj boyutu** | **358 byte** | 709 byte | **%49.5 daha küçük** |
| **Serileştirme süresi** | **0.16 µs** | 1.90 µs | **12.05× daha hızlı** |
| **Seri çözme süresi** | **0.42 µs** | 1.78 µs | **4.24× daha hızlı** |

**Uç Cihaz (Edge — Raspberry Pi / Jetson) Çıkarımı:**
Aynı olay bilgisini Protobuf ile taşımak ağ/telsiz bant genişliğini **yarı yarıya** azaltır ve serileştirme CPU yükünü **12 kat** düşürür. Bu sonuç ADR-003 kararımızı somut verilerle doğrulamaktadır.
