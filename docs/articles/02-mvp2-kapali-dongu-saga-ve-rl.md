# Yazı 2 (MVP-2): Jamming'den İnsan Onaylı Röle Planına — Go, PostGIS, Saf NumPy PPO (RL), Java Saga ve Kaos Testi

> *KALKAN Teknik Yazı Serisi — Bölüm 2 (Modül B: RÖLE-İKİZ & Üretime Hazırlık)*

## 1. İki Katmanlı Uzamsal Mimari: Neden Hem Redis GEO Hem PostGIS?
Ankara sahasında sürekli hareket eden 50 birimin konumunu işlerken tek bir veritabanına yüklenmek yerine iki katmanlı bir tasarım kurduk:
- **Go `telemetry-gateway` (`10.65 MiB` RAM, `31.4 MB` imaj):** Goroutine + `4096` kapasiteli sınırlı kanal (geri basınçta `HTTP 429`) + **Haversine `150 m/s` ışınlanma koruması** ile konumları kapıda temizleyip **Redis GEO**'ya (anlık harita için RAM) ve toplu olarak Kafka'ya (`units.positions.v1`) yazar.
- **Java 21 `scenario-svc`:** Konum tarihçesini TimescaleDB hypertable'da, karıştırma bölgelerini PostGIS `ST_Buffer` poligonlarında saklar; `"4 km yarıçapındaki birimler"` sorgusunu gerçek elipsoid mesafesiyle **`9.43 ms`**'de (`ST_DWithin`) döner. Eşzamanlı güncellemeler **Optimistic Locking (`HTTP 409`)** ve **Redis Cache-Aside** ile korunur.

## 2. Radyo Fiziği ve 4 Algoritmalı Optimizasyon (RL Gerçekten Daha mı İyi?)
`propagation-svc`, 433 MHz UHF bandında FSPL + sentetik Ankara DEM + **ITU-R P.526 Knife-Edge kırınım** + Jammer SINR matrisi üretir. Bu matris üzerinde 4 algoritmayı canlı yarıştırdık:
- **Temiz & Tek Jammer (`S1`, `S2`):** `Greedy`, `GA` ve sıfırdan saf NumPy ile yazdığımız `6.5 KB`'lık **PPO (RL)** ajanı aynı optimal skoru yakaladı (`%98.0` ve `%58.0`, rastgele yerleşime göre **2.41×**); PPO çıkarımı GA'dan **12–15× daha hızlı (`< 1 ms`)**!
- **Set Cover Tuzağı (`S4`):** `Greedy` yerel optimumda **`%77.8`**'de takılırken **PPO %100'ü `0.40 ms`'de** buldu!
- **Dürüst RL Eleştirisi (`S3` Çift Jammer):** PPO aynı `%50` kapsamayı yakalasa da dağılım kayması (*out-of-distribution*) yüzünden `STOP` diyemeyip 4. gereksiz röleyi seçti (`39.14` vs `42.64`). Sonuç: Üretimde `Greedy + PPO` hibrit seçimi en güvenli yoldur.

## 3. Orkestrasyon Saga, k6 Yük Testi ve Kaos Mühendisliği
- **`mission-orchestrator` (Java 21):** Jamming olayı geldiğinde **Redis dağıtık kilidi (`SET NX EX` + atomik Lua unlock)** alarak 5 servisi (`scenario → propagation → optimizer → netsim → scenario plan`) sıcak durumda **`54 ms`**'de koordine eder; plan operatör onayına (`proposed`) sunulur, onaylanınca eski aktif plan otomatik **`superseded`** olur.
- **Go `api-gateway` (`13.57 MiB` RAM) + k6 Yük Testi:** 20 eşzamanlı sanal kullanıcıyla 10 saniyede **7,404 istek (`737.2 req/sn`)**, **`%0` hata** ve **`p95 = 4.80 ms`** ölçüldü (JWT RBAC + Redis rate limit + W3C `traceparent` aktif).
- **NFR-07 Kaos Testi:** `scenario-svc` canlı trafik altında `docker kill` ile öldürülüp 20 yeni konum gönderildi; yeniden kalkınca Kafka'nın 45 sn `session.timeout.ms` rebalance'ı sonrası kaldığı offset'ten devam ederek **%0 veri kaybıyla (`251 → 281`)** kurtardı!

*Tüm ham benchmark ve kaos raporları için:* `docs/results/faz8..faz12` dosyalarına bakabilirsiniz.
