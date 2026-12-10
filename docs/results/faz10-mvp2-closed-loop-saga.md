# Faz 10 Sonuç Raporu — 🎯 MVP-2 Kapalı Döngü (`mission-orchestrator` Saga + `netsim-svc` + İnsan Onaylı C2)

- **Tarih:** 2026-12-10
- **Dal / PR:** `feat/faz10-mvp2-closed-loop` (PR #15)
- **Karar:** [ADR-010 (D-06: Önce Python + NetworkX, İleride ns-3)](../adr/ADR-010-ag-simulasyonu-secimi.md)
- **Yeni Sözleşme:** `contracts/proto/kalkan/planning/v1/planning.proto` (`PlanProposed`, `PlanApproved`, `PlanFailed`) + `contracts/events/topics.yaml`
- **Servisler:** `services/netsim-svc` (`:8008`, Python 3.12 + NetworkX), `services/mission-orchestrator` (`:8086`, Java 21 + Flyway `orchestrator_db` + Redis dağıtık kilit + Kafka), `services/scenario-svc` plan & onay uçları, `apps/c2-ui` MVP-2 Röle Planı & İnsan Onayı ekranı.

---

## 1. Canlı Kapalı Döngü Doğrulaması (`make faz10-mvp2`)

6 Modül B servisi (`telemetry-gateway`, `scenario-svc`, `propagation-svc`, `optimizer-svc`, `netsim-svc`, `mission-orchestrator`) canlı çalıştırılarak tüm **ALGILA → KARAR VER → YENİDEN YAPILANDIR** döngüsü doğrulandı:

| Test Senaryosu | Ölçülen Gerçek Sonuç | Durum |
|---|---|---|
| **Saga #1 (Greedy — ilk soğuk çağrı)** | 5 adım (`70 + 25 + 9 + 15 + 21 = 140 ms`) → `state=PROPOSED`, `planId` oluşturuldu | `PASS` |
| **Saga #2 (GA — ısınmış çağrı, jamming tetiği)** | 5 adım (`10 + 15 + 13 + 11 + 5 = 54 ms`) → `state=PROPOSED`, `planId` oluşturuldu | `PASS` |
| **İnsan Onayı #1 → #2 (`Human-in-the-Loop`)** | Plan #2 `approved` (`osman-operator`) olurken Plan #1 otomatik **`superseded`** durumuna geçti | `PASS` |
| **Transactional Outbox (`scenario_db.outbox`)** | 2 onayda **2 adet `planning.plan.approved.v1`** Protobuf zarfı aynı ACID işlemde yazıldı | `PASS` |
| **Saga Hata / Telafi Akışı (Boş Senaryo)** | `HTTP 502`, `state=FAILED` (`FETCHING_SCENARIO`), Redis kilidi `finally`'de serbest bırakıldı | `PASS` |
| **Kafka Olay Doğrulaması** | `planning.plan.proposed.v1`: **2 mesaj**, `planning.plan.failed.v1`: **1 mesaj** | `PASS` |
| **Veritabanı Bütünlüğü (`orchestrator_db`)** | `saga_instance`: 3 kayıt (`2 PROPOSED, 1 FAILED`), `saga_step_log`: 11 adım kaydı | `PASS` |

> **Gerçekçi Fizik Gözlemi:** Canlı testte `scenario_db`'de Faz 8'den kalan **3 eşzamanlı aktif karıştırma bölgesi (`S1`, `S2`, `S3` — her biri 42 dBm)** bulunduğu için ağ simülatörü bağlantıyı `0.098` (`%9.8`), gecikmeyi `21.8 ms`, paket kaybını `%90.24` olarak ölçtü — yani ağır çoklu-jammer altında model iyimser yalan söylemeyip gerçek darboğazı operatöre şeffaf biçimde raporladı!

---

## 2. Kaynak Kullanımı, Birim Testleri ve CI Özeti

| Servis | Dil / Motor | Canlı RAM (`docker stats`) | Docker İmajı | Birim Testi & Kapsama |
|---|---|---:|---:|---|
| **`netsim-svc`** | Python 3.12 + NetworkX | **55.66 MiB** | 272 MB | 4/4 `PASS`, **%97.84** (`0.43s`) |
| **`mission-orchestrator`** | Java 21 + Spring Boot 3.4 | **297.1 MiB** | 413 MB | 3/3 JUnit 5 `PASS` (`6s`) |
| `scenario-svc` (güncellendi) | Java 21 + PostGIS | 361.8 MiB | 413 MB | 5/5 JUnit 5 `PASS` (`5s`) |
| `c2-ui` (MVP-2 onay & harita) | Next.js 14 / TypeScript | — | — | Üretim derlemesi `PASS` (`12s`) |

- **Sözleşme Doğrulaması (`make proto-check`):** `Buf lint` + `Buf build` **0 hata / 0 uyarı**.
- **CI:** 19 → **21 otomatik kontrol** (`netsim-svc-test`, `mission-orchestrator-test` eklendi).

---

## 3. Mimari Değerlendirme (Avantaj / Dezavantaj)

- **Orkestrasyon Saga + Redis Dağıtık Kilit (`SET NX EX` + Lua unlock):**
  - *Avantajı:* 5 mikroservisi tek bir yerde izlenebilir (`saga_instance` + `saga_step_log`) hâle getirir; aynı senaryoya eşzamanlı 2 jammer düştüğünde çakışan plan üretilmesini engeller; zaman aşımında (`8 sn`) kilitlenmeden `FAILED` durumuna düşer.
  - *Dezavantajı:* Orkestratör merkezi koordinasyon noktasıdır; yüksek erişilebilirlik için Faz 12 Kubernetes'te en az 2 replika (stateless + ortak Postgres/Redis) ile çalıştırılmalıdır.
- **NetworkX vs ns-3 (ADR-010):** `54 ms` toplam Saga süresinin yalnızca `11–15 ms`'si `netsim-svc`'de harcandı; bu sayede operatör 1 saniyenin altında yeni röle önerisi alabiliyor. MAC katmanı çarpışma/CSMA ayrıntısı gerekirse aynı HTTP sözleşmesi arkasına `ns-3` takılabilir.
