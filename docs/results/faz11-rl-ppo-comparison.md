# Faz 11 Sonuç Raporu — Pekiştirmeli Öğrenme (Saf NumPy PPO) vs Random / Greedy / Genetik Algoritma

- **Tarih:** 2026-12-10
- **Dal / PR:** `feat/faz11-rl-ppo-optimizer` (PR #16)
- **Kod:** `services/optimizer-svc/src/optimizer_svc/rl_env.py`, `rl_ppo.py`, `weights/ppo_policy.npz` (`6.5 KB`)

---

## 1. Ortam (Environment) ve PPO Ajan Tasarımı

- **Sıralamadan Bağımsız Özellik Uzayı (`FEATURE_DIM = 9`):** Politika ağı sabit tepe kimliklerini ezberlemek yerine her aday tepe için 9 fiziksel/topolojik özellik (`marginal_cov`, `total_cov`, `uniqueness`, `sinr_gain`, `site_mean_sinr`, `rem_budget`, `curr_cov`, `2-step lookahead`, `is_stop`) görür. Böylece farklı tepe ve birim sayılarındaki sahalara doğrudan genellenir.
- **Ödül Fonksiyonu (Teleskopik Potansiyel Şekillendirme):** $r_t = (\text{score}_t - \text{score}_{t-1}) / 100$. Bölüm boyunca toplanan ödüller doğrudan nihai çok amaçlı röle skoruna eşittir.
- **Ağ & Eğitim (Saf NumPy — GPU / PyTorch Yok):** Wide&Deep Actor-Critic (`9 → 24 tanh → 1` + doğrusal skip) + PPO Clipped Surrogate ($\varepsilon = 0.2$, entropi bonusu `0.015`) + Adam optimizatörü:
  - **800 eğitim bölümü (50 iterasyon × 16 bölüm):** **`0.605 saniye`** (CPU)
  - **Öğrenme eğrisi (ortalama bölüm skoru):** **`52.06` → `82.96`** (`+30.90` puan artış)
  - **Ağırlık dosyası:** **`6,672 byte` (`6.5 KB`)** · **Canlı servis RAM'i:** **`49.6 MiB`**

---

## 2. 4 Senaryo × 4 Algoritma Karşılaştırma Tablosu (Canlı `make faz9-bench`)

| Senaryo | Algoritma | Bağlı Oran | Röle | Ort. SINR (dB) | Skor | Çıkarım (ms) | Seçilen Tepeler |
|---|---|---:|---:|---:|---:|---:|---|
| **S1:** Temiz Ankara (50 Birim, $K \le 3$) | `random` (20 ort.) | 65.9% | 3 | 20.97 | 62.74 | 0.012 | S-DOGU-2, S-GUNEY-3, S-VADIK-10 |
| **S1:** Temiz Ankara (50 Birim, $K \le 3$) | **`greedy`** | **98.0%** | **3** | **29.96** | **97.99** | **0.151** | S-GUNEY-3, S-KB-7, S-GD-9 |
| **S1:** Temiz Ankara (50 Birim, $K \le 3$) | **`ga`** | **98.0%** | **3** | **29.96** | **97.99** | 12.228 | S-GUNEY-3, S-KB-7, S-GD-9 |
| **S1:** Temiz Ankara (50 Birim, $K \le 3$) | **`ppo` (RL)** | **98.0%** | **3** | **29.96** | **97.99** | **0.955** | S-GUNEY-3, S-KB-7, S-GD-9 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | `random` (20 ort.) | 24.1% | 3 | -3.56 | 12.74 | 0.015 | S-DOGU-2, S-GUNEY-3, S-VADIK-10 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | **`greedy`** | **58.0%** | **3** | **9.04** | **50.66** | **0.154** | S-GUNEY-3, S-KB-7, S-GB-8 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | **`ga`** | **58.0%** | **3** | **9.04** | **50.66** | 11.986 | S-GUNEY-3, S-KB-7, S-GB-8 |
| **S2:** Merkez Jammer (42 dBm, $K \le 3$) | **`ppo` (RL)** | **58.0%** | **3** | **9.04** | **50.66** | **0.795** | S-GUNEY-3, S-KB-7, S-GB-8 |
| **S3:** Çift Jammer + 4 Küme ($K \le 4$) | `random` (20 ort.) | 22.0% | 4 | -10.57 | 5.45 | 0.016 | S-DOGU-2, S-GUNEY-3, S-MERKEZ-5, S-VADIK-10 |
| **S3:** Çift Jammer + 4 Küme ($K \le 4$) | **`greedy`** | **50.0%** | **3** | **8.98** | **42.64** | **0.202** | S-KB-7, S-GB-8, S-GD-9 |
| **S3:** Çift Jammer + 4 Küme ($K \le 4$) | **`ga`** | **50.0%** | **3** | **8.98** | **42.64** | 13.047 | S-KB-7, S-GB-8, S-GD-9 |
| **S3:** Çift Jammer + 4 Küme ($K \le 4$) | `ppo` (RL) | 50.0% | 4 | 8.98 | 39.14 | 0.862 | S-BATI-4, S-KB-7, S-GB-8, S-GD-9 |
| **S4:** Set Cover Tuzağı (18 Birim, $K \le 2$) | `random` | 77.8% | 2 | 12.89 | 75.29 | 0.011 | TRAP-S0, TRAP-S1 |
| **S4:** Set Cover Tuzağı (18 Birim, $K \le 2$) | `greedy` | 77.8% | 2 | 12.89 | 75.29 | 0.029 | TRAP-S0, TRAP-S1 |
| **S4:** Set Cover Tuzağı (18 Birim, $K \le 2$) | **`ga`** | **100.0%** | **2** | **20.00** | **100.00** | 5.976 | TRAP-S1, TRAP-S2 |
| **S4:** Set Cover Tuzağı (18 Birim, $K \le 2$) | **`ppo` (RL)** | **100.0%** | **2** | **20.00** | **100.00** | **0.403** | TRAP-S1, TRAP-S2 |

---

## 3. Dürüst Analiz: RL Ne Zaman Kazanır, Ne Zaman Kaybeder?

1. **PPO'nun Parladığı Yer (`S1`, `S2`, `S4`):**
   - `S1` ve `S2`'de `GA` ile birebir aynı küresel optimal skoru yakalayıp **GA'dan 12.8× – 15.1× daha hızlı (`< 1 ms`)** çıkarım yaptı!
   - `S4` (Set Cover Tuzağı)'nda **`Greedy` %77.8'de takılırken PPO `TRAP-S1 + TRAP-S2` kombinasyonunu bulup %100'e ulaştı** — hem Greedy'yi kalitede yendi, hem GA'yı hızda **14.8×** geçti (`0.403 ms` vs `5.976 ms`)!
2. **PPO'nun Kaybettiği Yer (`S3`) ve Neden?**
   - `S3`'te (çift jammer, kapsama %50'de tıkalı) PPO aynı %50 kapsama ve `8.98 dB` SINR'ı bulmasına rağmen 3. röleden sonra `STOP` demek yerine 4. bir röle (`S-BATI-4`) daha seçerek **`-3.5` röle cezası yedi (`39.14` vs `42.64`)**.
   - **Neden?** RL politikası eğitim dağılımında kapsama henüz %50'deyken ek röle seçmenin genelde ödülü artırdığını öğrendiği için, ağır çift-jammer dağılım kaymasında (*out-of-distribution*) erken durma (`STOP`) kararında tereddüt etti. `Greedy` ve `GA` ise doğrudan mevcut matrisin kesin skor fonksiyonunu sorguladığı için 4. rölenin net zararda olduğunu anında gördü!
3. **Pratik Üretim Önerisi (Hibrit Strateji):**
   - Küçük/orta tepe sayısında (< 20 aday) **`Greedy` + `PPO` ikisini birden `< 1.2 ms`'de koşturup daha yüksek skor vereni seçmek** hem RL'in tuzak aşma gücünü hem Greedy'nin kesin durma garantisini birlikte verir!

---

## 4. Test & Kapsama
- `optimizer-svc`: **5/5 pytest `PASS`**, **%90.27 kapsama** (`0.83s`).
