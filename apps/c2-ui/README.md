# c2-ui (KALKAN Komuta-Kontrol Arayüzü — MVP-1)

## Ne İş Yapar?
KALKAN-SPEKTRUM (Modül A) için canlı taktik komuta-kontrol ekranıdır (`http://localhost:3001`):
- **Sensör Haritası (Leaflet):** S1, S2, S3 sensör konumlarını ve aktif jamming tespit edilen sensörlerde kırmızı uyarı bölgesini gösterir.
- **Canlı Alarm Paneli (SignalR):** C# `alert-svc` (`/hubs/alerts`) üzerinden anlık gelen `AlertRaised` / `AlertUpdated` alarmlarını gösterir; operatör tek tıkla `ONAYLA (ACK)` ve `KAPAT (RESOLVE)` işlemi yapar.
- **Spektrogram Görüntüleyici & Tespitler:** MinIO'daki (`kalkan-spectrograms`) canlı Inferno spektrogram PNG karelerini sunucu tarafı `/api/spectrogram` vekili üzerinden güvenli gösterir; YOLO tespitleri ve `BPSK/QPSK/16QAM/FM` modülasyon etiketlerini listeler.

## Çalıştırma
```bash
make faz6-mvp1
# Ardından tarayıcıda aç: http://localhost:3001
```
