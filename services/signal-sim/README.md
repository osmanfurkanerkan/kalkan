# signal-sim

**Dil:** Python (NumPy + gRPC) | **Modül:** A (KALKAN-SPEKTRUM) | **Sahibi olduğu veri:** Ground truth etiket dosyası (`ground_truth.jsonl`)

## Ne yapar?
YAML senaryo dosyasına göre birden fazla sanal sensör için eşzamanlı sentetik IQ verisi (`BPSK`, `QPSK`, `16QAM`, `FM`, geniş bant gürültü, frekans tarama `sweep`) ve doğru cevap (**ground truth**) etiketleri üretir; `sensor-ingest` servisine gRPC client-streaming ile gönderir.

## Dinlediği olaylar
Yok (veri kaynağıdır; YAML senaryo dosyasını okur).

## Yayınladığı olaylar / Çağrılar
- **gRPC Client Streaming:** `kalkan.spectrum.v1.SensorIngestService/StreamIq`

## Yerelde Çalıştırma ve Test
```bash
# Birim testlerini Docker içinde çalıştır
make test-signal-sim

# Canlı uçtan uca Faz 1 demosu (sensor-ingest + signal-sim + MinIO + Kafka)
make faz1-e2e
```

## Etik Not
Tamamen sentetik (bilgisayar üretimi) IQ verisi üretir; hiçbir donanıma RF yayını yapmaz.
