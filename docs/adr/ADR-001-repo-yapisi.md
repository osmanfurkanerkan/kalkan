# ADR-001: Repo Yapısı — Monorepo

- **Tarih:** 2026-11-28
- **Durum:** Kabul edildi
- **İlgili Karar:** D-15

## Bağlam
KALKAN; Python, Java, Go, Rust ve C# ile yazılacak çok sayıda mikroservis, ortak sözleşmeler (`contracts/`), yerel ve Kubernetes dağıtım dosyaları (`deploy/`) ile ML/senaryo dosyalarını içerir. Tek geliştirici olarak bu parçaların sürümlerini ve sözleşme uyumluluğunu en az operasyon yüküyle yönetmemiz gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Monorepo | Sözleşmeler ve servisler aynı repoda; tek `make up`; yapay zekâ ajanı tüm bağlamı tek yerde görür | Repo büyüdükçe CI'da klasör bazlı filtreleme (path filtering) gerekir |
| B. Polyrepo | Büyük çoklu ekip yapılarında bağımsız erişim ve sürümleme | Tek geliştirici için 15+ repo senkronizasyonu ve sözleşme paketleme yükü ağır |

## Karar
**A — Monorepo** seçildi. Tüm servisler `services/<servis-adi>/` altında kendi `Dockerfile`, bağımlılık ve testleriyle yalıtılmış olarak tek Git deposunda yaşayacak (**Monorepo ≠ Monolit**).

## Sonuçlar
- **Olumlu:** `contracts/` değişiklikleri ve servis güncellemeleri kolayca izlenir; CI/CD ve yerel geliştirme tek noktadan yönetilir.
- **Olumsuz / ödünleşim (trade-off):** Tüm servislerin Git geçmişi tek depoda birikir; ileride GitHub Actions iş akışlarında `paths:` filtresiyle yalnızca değişen servisin test edilmesi gerekecektir.
- **Ne zaman tekrar değerlendirilmeli?** Proje birden fazla bağımsız ürün ekibine bölündüğünde veya belirli bir servisin erişim yetkisi ayrıştırılmak istendiğinde.
