# ADR-002: Mesaj Altyapısı — Apache Kafka (KRaft)

- **Tarih:** 2026-11-28
- **Durum:** Kabul edildi
- **İlgili Karar:** D-01

## Bağlam
KALKAN'da spektrum olayları, jamming tespitleri, birim konumları ve yeniden planlama iş akışları servisler arasında asenkron olaylar (events) olarak akacak. Aynı olayı birden fazla servisin bağımsız okuyabilmesi (`alert-svc`, `mission-orchestrator`, `spectrum-query-svc`) ve gerekirse geçmiş olayların tekrar oynatılabilmesi (**replay**) gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Apache Kafka (KRaft) | Sektör standardı, olay saklama ve replay güçlü, ZooKeeper'sız modern mod, geniş ekosistem (Schema Registry, Debezium) | JVM tabanlı olduğu için yerelde ~512 MB–1 GB RAM tüketir; uç cihazlarda (edge) ağırdır |
| B. RabbitMQ | Kolay kurulum, esnek kuyruk yönlendirme | Klasik modelde olay saklama ve replay zayıf |
| C. NATS JetStream | Çok hafif (Go, ~20–50 MB RAM), edge dostu | Enterprise/savunma ekosisteminde Kafka kadar yaygın değil |
| D. Redpanda | C++, JVM'siz, Kafka wire-protocol uyumlu, daha düşük RAM | BSL lisans farkı ve daha küçük topluluk |

## Karar
**A — Apache Kafka (KRaft modu)** seçildi. Sektör standardı olan olay akışı mimarisini birinci elden öğrenmek için en yüksek değeri sunar.

## Sonuçlar
- **Olumlu:** Servisler gevşek bağlı (**loosely coupled**) çalışır; consumer group ve offset modeliyle mesaj kaybı olmadan ölçeklenebilir.
- **Olumsuz / ödünleşim (trade-off):** Yerel makinede RAM maliyeti görece yüksektir; uç cihazda (Raspberry Pi/Jetson) doğrudan broker çalıştırmak yerine merkezde konumlanır.
- **Ne zaman tekrar değerlendirilmeli?** Yerel geliştirme ortamı RAM açısından zorlanırsa, **uygulama kodunda tek satır değiştirmeden** `docker-compose.yml` içinde **D (Redpanda)** ile değiştirilebilir.
