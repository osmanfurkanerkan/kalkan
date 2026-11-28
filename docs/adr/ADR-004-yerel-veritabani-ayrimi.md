# ADR-004: Yerelde Veritabanı Ayrımı

- **Tarih:** 2026-11-28
- **Durum:** Kabul edildi
- **İlgili Karar:** D-11

## Bağlam
KALKAN'da `database-per-service` ilkesi gereği `spectrum-db`, `scenario-db`, `alert-db` ve `orchestrator-db` birbirinden bağımsız veritabanlarıdır. Yerel geliştirme bilgisayarında bu izolasyonu korurken RAM tüketimini makul tutmamız gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Her servis için ayrı PostgreSQL container'ı | Fiziksel olarak en gerçekçi izolasyon | 4+ Postgres örneği yerelde ~0.8–1.2 GB ek RAM tüketir |
| B. Tek PostgreSQL container + servis başına ayrı veritabanı ve ayrı kullanıcı | Düşük RAM (~200 MB); yetki bazlı izolasyon ile çapraz erişim engellenir; uygulama kodu A ile %100 aynıdır | Fiziksel CPU/disk paylaşılır |
| C. Tek veritabanı + servis başına ayrı şema (`schema`) | En hafif | Yanlışlıkla çapraz `JOIN`/FK atma riski yüksek |

## Karar
**B — Tek PostgreSQL container'ı (PostGIS + TimescaleDB), servis başına ayrı veritabanı ve yalnızca kendi veritabanına yetkili ayrı kullanıcı** seçildi.

## Sonuçlar
- **Olumlu:** Yerel geliştirme ortamı hızlı ve hafif kalır; `database-per-service` disiplini veritabanı kullanıcı yetkileriyle zorunlu tutulur.
- **Olumsuz / ödünleşim (trade-off):** Bir servisin ağır sorgusu yerelde aynı Postgres işlemcisini etkileyebilir.
- **Ne zaman tekrar değerlendirilmeli?** Faz 12'de Kubernetes ortamına geçildiğinde her servis kendi bağımsız PostgreSQL örneğine (seçenek A) yalnızca bağlantı adresi (`DATABASE_URL`) değiştirilerek taşınacaktır.
