# ADR-003: Olay Şema Formatı, Schema Registry ve Olay Zarfı

- **Tarih:** 2026-11-28
- **Durum:** Kabul edildi
- **İlgili Karar:** D-02

## Bağlam
KALKAN'da 5 farklı programlama dili (Python, Java, Go, Rust, C#) hem gRPC üzerinden senkron hem Kafka üzerinden asenkron haberleşecek. Farklı dillerdeki servislerin şema değişikliklerinde birbirini kırmaması, mesaj boyutlarının ve serileştirme maliyetinin düşük kalması gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Protobuf + Apicurio Registry | gRPC ve Kafka için tek sözleşme dili (`.proto`), 5 dilde otomatik tip-güvenli kod, Apache-2.0 açık kaynak | Confluent kadar çok hazır örnek yok |
| B. Protobuf + Confluent Schema Registry | En yaygın dokümantasyon ve hazır istemci desteği | Confluent Community License (saf açık kaynak değil) |
| C. Avro + Confluent | Kafka dünyasında klasik | gRPC için ayrıca `.proto` gerekir (iki şema dili bakım yükü) |
| D. JSON Schema | İnsan tarafından kolay okunur | Büyük mesaj boyutu, yavaş parsing, uç cihazda yüksek bant genişliği/CPU maliyeti |
| Zarf: E (Kendi zarfımız) / F (CloudEvents) | E sade ve öğretici; F endüstri standardı | E dış araçlarla doğrudan standart uyumlu değil |

## Karar
**A + E — Protocol Buffers (Protobuf) + Apicurio Registry + Kendi Olay Zarfımız** seçildi. Tüm sözleşmeler `contracts/proto/` altında tek kaynak olarak tutulacak.

## Sonuçlar
- **Olumlu:** Tek şema dili (`.proto`), ikili (binary) serileştirme ile düşük boyut ve düşük CPU/bellek maliyeti (edge dostu), %100 açık kaynak uyumluluk kontrolü.
- **Olumsuz / ödünleşim (trade-off):** İkili mesajlar çıplak gözle okunamaz (debug için araç/CLI gerekir); Apicurio istemci ayarları her dilde dikkatli yapılandırılmalıdır.
- **Ne zaman tekrar değerlendirilmeli?** Faz 1'de Protobuf vs. JSON benchmark'ı ile hız/boyut kazanımı ölçülecek; Faz 12'de dış sistem entegrasyonu gerekirse **F (CloudEvents)** zarfı yeniden değerlendirilebilir.
