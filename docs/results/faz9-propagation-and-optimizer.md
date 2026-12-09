# Faz 9 Sonuç Raporu — Radyo Yayılım Fiziği (`propagation-svc`) ve Röle Optimizasyonu (`optimizer-svc`)

- **Tarih:** 2026-12-10
- **Dal / PR:** `feat/faz9-propagation-and-optimizer` (PR #14)
- **Karar:** [ADR-009 (D-05: Kademeli Fizik Modeli)](../adr/ADR-009-radyo-yayilim-modeli.md)
- **Servisler:** `services/propagation-svc` (`:8006`, Python 3.12 + FastAPI + NumPy) ve `services/optimizer-svc` (`:8007`, Python 3.12 + FastAPI)

---

## 1. Fizik Modeli ve Çok Amaçlı Skor

- **Yayılım modeli (`propagation-svc`):** 433 MHz UHF taktik bandında `FSPL + Log-Distance` ($n = 2.85$) yol kaybı + Sentetik Ankara Sayısal Yükseklik Modeli (DEM) üzerinde 21 örneklemli **ITU-R P.526 Knife-Edge kırınım kaybı** (4/3 etkin yer eğriliği dahil) + aktif jammer kaynaklarının doğrusal (mW) toplamıyla **SINR** hesabı.
- **Bağlantı koşulu:** $P_{rx} \ge -98\text{ dBm}$ **ve** $SINR \ge 6.0\text{ dB}$.
- **Optimizasyon skoru (`optimizer-svc`):**
  $$\text{score} = 100 \cdot \text{connected\_ratio} + 0.35 \cdot \text{clip}(\text{avg\_sinr\_db}, -10, 40) - 3.5 \cdot \text{relay\_count}$$

---

## 2. 3 Senaryo × 3 Algoritma Karşılaştırma Tablosu (Canlı `make faz9-bench`)

Her senaryoda **50 taktik birim** ve **12 Ankara aday tepesi** (`UHF-RELAY-HIGH` uyumlu `36 dBm`, `6 dBi`) kullanıldı. Rastgele (random) algoritma tek şanslı/şanssız çekime bağlı kalmaması için **20 farklı tohumun (seed) ortalaması** olarak ölçüldü:

| Senaryo | Algoritma | Bağlı Oran | Röle | Ort. SINR (dB) | Skor | Süre (ms) | Seçilen Tepeler |
|---|---|---:|---:|---:|---:|---:|---|
| **S1:** Temiz Ankara (Jammer Yok, $K \le 3$) | `random` (20-deneme ort.) | 65.9% | 3 | 20.97 | 62.74 | 0.010 | S-DOGU-2, S-GUNEY-3, S-VADIK-10 |
| **S1:** Temiz Ankara (Jammer Yok, $K \le 3$) | **`greedy`** | **98.0%** | **3** | **29.96** | **97.99** | **0.141** | S-GUNEY-3, S-KB-7, S-GD-9 |
| **S1:** Temiz Ankara (Jammer Yok, $K \le 3$) | **`ga`** | **98.0%** | **3** | **29.96** | **97.99** | 11.553 | S-GUNEY-3, S-KB-7, S-GD-9 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | `random` (20-deneme ort.) | 24.1% | 3 | -3.56 | 12.74 | 0.008 | S-DOGU-2, S-GUNEY-3, S-VADIK-10 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | **`greedy`** | **58.0%** | **3** | **9.04** | **50.66** | **0.133** | S-GUNEY-3, S-KB-7, S-GB-8 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | **`ga`** | **58.0%** | **3** | **9.04** | **50.66** | 11.792 | S-GUNEY-3, S-KB-7, S-GB-8 |
| **S3:** Çift Jammer + 4 Dağınık Küme ($K \le 4$) | `random` (20-deneme ort.) | 22.0% | 4 | -10.57 | 5.45 | 0.009 | S-DOGU-2, S-GUNEY-3, S-MERKEZ-5, S-VADIK-10 |
| **S3:** Çift Jammer + 4 Dağınık Küme ($K \le 4$) | **`greedy`** | **50.0%** | **3** | **8.98** | **42.64** | **0.190** | S-KB-7, S-GB-8, S-GD-9 |
| **S3:** Çift Jammer + 4 Dağınık Küme ($K \le 4$) | **`ga`** | **50.0%** | **3** | **8.98** | **42.64** | 12.610 | S-KB-7, S-GB-8, S-GD-9 |

---

## 3. Dürüst Mühendislik ve Mülakat Analizi

1. **Rastgeleye göre somut kazanım:** Akıllı algoritmalar (`greedy` ve `ga`), temiz senaryoda bağlantıyı **%65.9 → %98.0** (+32.1 puan), tek jammer'da **%24.1 → %58.0** (**2.41×**), çift jammer'da ise **daha az röleyle (4 yerine 3 röle!) %22.0 → %50.0** (**2.27×**) seviyesine çıkardı.
2. **Neden 12 Ankara tepesinde `greedy` ile `ga` aynı sonucu verdi?**
   - Coğrafi olarak ayrışık tepeler üzerindeki maksimum kapsama problemi **alt-modüler (submodular)** özellik gösterir: bir tepe eklemenin marjinal faydası azalan verim yasasına uyar. Teorik olarak açgözlü (greedy) algoritma alt-modüler problemlerde en kötü durumda bile optimalin en az $(1 - 1/e) \approx \%63.2$'sini garanti eder; pratikte çoğunlukla küresel optimuma ulaşır — üstelik **GA'dan ~80× daha hızlı (`0.14 ms` vs `11.6 ms`)**!
3. **Peki Genetik Algoritma (GA) ne zaman Greedy'yi yener?**
   - Aday tepelerin kapsama alanları karmaşık biçimde örtüştüğünde (klasik *Set Cover* tuzağı), Greedy ilk adımda en büyük tekil tepeyi seçip yerel optimumda takılır. `tests/test_optimizer.py` içindeki `test_ga_escapes_greedy_local_optimum` birim testinde bunu somut kanıtladık: **Greedy 5/6 (%83.3)** kalırken **GA `{S1, S2}` ikilisini bulup 6/6 (%100)** sağladı!
   - Sonuç: Acil milisaniyelik tepki gerektiğinde `greedy`, karmaşık/örtüşen kısıtlarda (veya Faz 11'de RL ile kıyaslanırken) `ga` tercih edilir.

---

## 4. Kaynak Kullanımı, Test ve CI Özeti

| Servis | Canlı RAM (`docker stats`) | Docker İmajı | Birim Testi & Kapsama |
|---|---:|---:|---|
| `propagation-svc` | **45.54 MiB** | 332 MB | 4/4 `PASS`, **%99.16** (`0.44s`) |
| `optimizer-svc` | **43.92 MiB** | 251 MB | 4/4 `PASS`, **%85.21** (`0.43s`) |

- **CI:** 17 → **19 otomatik kontrol** (`propagation-svc-test`, `optimizer-svc-test` eklendi).
- **Bilinen Sınır (Dürüstlük):** Sentetik DEM modeli gerçek binalardan çoklu yansıma (ray-tracing) yapmaz; gerçek SRTM yükseklik haritası veya Sionna RT aynı HTTP sözleşmesi arkasına takılabilir.
