# ADR-005: Yapay Zekâ Ajan Kural Dosyası

- **Tarih:** 2026-11-28
- **Durum:** Kabul edildi
- **İlgili Karar:** D-17

## Bağlam
KALKAN, yapay zekâ destekli (Google Antigravity + Gemini) ve uzun soluklu bir projedir. Her yeni oturumda öğretici üslubun, Türkçe yorum etiketlerinin, `contracts/` korumasının ve Git/PR kurallarının otomatik olarak uygulanması gerekiyor.

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A. Sadece `GEMINI.md` | Antigravity otomatik okur, tek dosya | Diğer ajan araçlarında standart değil |
| B. Sadece `AGENTS.md` | Hem Antigravity hem çoğu modern ajan aracı otomatik keşfeder; tek doğru kaynak (single source of truth) | — |
| C. `GEMINI.md` + `AGENTS.md` | İki araç standardı birlikte | İki dosyayı senkron tutma ihtiyacı |
| D. `.agents/rules/*.md` + `AGENTS.md` | Modüler kural klasörü | Faz 0 için fazladan yapı |

## Karar
**B — Repo kökünde tek dosya olarak `AGENTS.md`** seçildi. Antigravity'nin repo kökündeki `AGENTS.md` dosyasını otomatik keşfettiği doğrulandı.

## Sonuçlar
- **Olumlu:** Kurallar tek bir dosyada yaşar (drift riski yok); tüm önemli kurallar için `docs/KALKAN_PROJE.md` Bölüm 2'ye yönlendirir, bağlam penceresini gereksiz şişirmez.
- **Olumsuz / ödünleşim (trade-off):** İleride dile özel çok sayıda ayrı kural gerekirse `.agents/rules/` altına bölünmesi gerekebilir.
- **Ne zaman tekrar değerlendirilmeli?** 3+ dilde (Java, Rust, Go) aktif geliştirme başlayıp dile özel kural setleri büyüdüğünde.
