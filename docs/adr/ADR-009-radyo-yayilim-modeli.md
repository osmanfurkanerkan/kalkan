# ADR-009: Radyo Yayılım Modeli Seçimi (D-05)

- **Durum:** Kabul edildi (Faz 9 — 2026-12-10)
- **Karar Sahibi:** Osman Furkan Erkan
- **İlgili Bölüm:** `docs/KALKAN_PROJE.md` Bölüm 7.2.5 ve Bölüm 17 (D-05)

## Bağlam

Modül B (`RÖLE-İKİZ`) kapsamında bir röle istasyonunun sahadaki taktik birimlere ulaşabilip ulaşamadığını ve aktif bir karıştırma (jamming) kaynağının bu bağı koparıp koparmadığını gerçekçi biçimde hesaplamamız gerekiyor. Aynı modelin hem `optimizer-svc` tarafından saniyede yüzlerce aday yerleşim için hızlıca çağrılabilmesi hem de CPU-only ortamlarda (yerel MacBook + GitHub Actions CI + uç cihaz) çalışması gerekiyor.

## Seçenekler

1. **A. Kademeli Fizik Modeli (FSPL / Log-Distance + Sentetik DEM Knife-Edge Görüş Hattı + Jammer SINR)** — *Seçildi*
2. **B. Doğrudan NVIDIA Sionna RT (Işın İzleme)** — CUDA GPU gerektirir; yerel Mac ve CI runner'larında ağır ve yavaş.
3. **C. ITM (Longley-Rice) C++ Bağlaması** — Derleme/bağımlılık karmaşıklığı yüksek; deterministik birim testi kurulumu zahmetli.

## Karar

**Seçenek A** seçildi:
- **Serbest Uzay + Log-Distance Yol Kaybı:** 433 MHz UHF taktik bandında mesafeye bağlı temel sinyal zayıflaması (`FSPL` + çevresel yol kaybı üssü).
- **Sentetik Ankara DEM + Knife-Edge Kırınım (ITU-R P.526 tek keskin kenar yaklaşımı):** Verici ile alıcı arasındaki arazi kesitinde 20 noktada yükseklik örneklenir; en yüksek tepe/sırt Fresnel bölgesini kesiyorsa Fresnel-Kirchhoff parametresi ($v$) üzerinden ek kırınım kaybı (`dB`) eklenir.
- **Jammer Gürültüsü ve SINR:** Aktif `jamming_zone` kaynaklarının her birimde oluşturduğu parazit gücü termal gürültü tabanına doğrusal (mW) olarak eklenir; $SINR \ge \text{eşik}$ ve $P_{rx} \ge \text{hassasiyet}$ sağlanıyorsa bağ kurulur.

## Sonuçlar

- **Artıları:** Saf NumPy/Python ile CPU'da milisaniye düzeyinde çalışır (Mac ısınmaz), gerçek telekomünikasyon fiziğini şeffaf biçimde öğretir ve aynı HTTP sözleşmesi arkasına ileride Sionna RT veya gerçek SRTM GeoTIFF takılabilir.
- **Eksileri:** Kentsel binalardan çoklu yansıma (multipath ray-tracing) modellemez; bu sınır raporlarda açıkça belirtilir.
