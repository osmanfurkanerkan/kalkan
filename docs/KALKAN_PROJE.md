# KALKAN — Spektrum Farkındalıklı Taktik Haberleşme Platformu

> **Proje Spesifikasyonu ve Gereksinim Dokümanı (Software Requirements Specification — SRS, yani "yazılım gereksinimleri belgesi")**
>
> | Alan | Değer |
> |---|---|
> | Doküman sürümü | v0.1 (taslak) |
> | Tarih | 28 Kasım 2026 |
> | Sahibi | Osman Furkan Erkan |
> | Durum | Taslak — Faz 0 öncesi |
> | Geliştirme ortamı | Google Antigravity + Gemini 4 Neon (yapay zekâ destekli kodlama) |
> | Ana amaç | Mikroservis mimarisini **gerçek ve zor bir sistem kurarak** öğrenmek |

---

## İçindekiler

1. [Bu doküman nedir, nasıl kullanılır?](#1-bu-doküman-nedir-nasıl-kullanılır)
2. [Yapay zekâ ajanı (Gemini Neon) için çalışma kuralları](#2-yapay-zekâ-ajanı-gemini-neon-için-çalışma-kuralları)
3. [Proje özeti](#3-proje-özeti)
4. [Alan sözlüğü (radyo, sinyal, ağ terimleri)](#4-alan-sözlüğü)
5. [Teknoloji yığını — "Bu nedir, nerede kullanıyoruz?"](#5-teknoloji-yığını--bu-nedir-nerede-kullanıyoruz)
6. [Mimari: büyük resim](#6-mimari-büyük-resim)
7. [Servislerin detaylı tanımı](#7-servislerin-detaylı-tanımı)
8. [Olay akışı ve Kafka topic kataloğu](#8-olay-akışı-ve-kafka-topic-kataloğu)
9. [Veritabanı tasarımı (öğrenerek)](#9-veritabanı-tasarımı-öğrenerek)
10. [API ve mesaj sözleşmeleri](#10-api-ve-mesaj-sözleşmeleri)
11. [Gereksinimler](#11-gereksinimler)
12. [Klasör yapısı](#12-klasör-yapısı)
13. [Yol haritası (fazlar)](#13-yol-haritası-fazlar)
14. [Test stratejisi](#14-test-stratejisi)
15. [Güvenlik](#15-güvenlik)
16. [Gözlemlenebilirlik (observability)](#16-gözlemlenebilirlik-observability)
17. [Açık karar noktaları (çoktan seçmeli)](#17-açık-karar-noktaları-çoktan-seçmeli)
18. [Etik ve kapsam sınırları](#18-etik-ve-kapsam-sınırları)
19. [Riskler](#19-riskler)
20. [Ekler (şablonlar, örnekler)](#20-ekler)

---

## 1. Bu doküman nedir, nasıl kullanılır?

Bu dosya projenin **"anayasası"**dır. İki okuyucusu vardır:

1. **Ben (Osman):** Neyi, neden, hangi sırayla yaptığımı burada görürüm.
2. **Yapay zekâ ajanı (Gemini 4 Neon / Antigravity):** Her oturumda bu dosyayı okuyup projenin bağlamını, kurallarını ve sınırlarını buradan öğrenir.

**Nasıl kullanılır?**

- Dosya repo kökünde `docs/PROJE.md` olarak durur.
- Ajana her yeni görevde şu cümleyle başlanır: *"`docs/PROJE.md` dosyasını oku, özellikle Bölüm 2'deki kurallara uy. Şu an Faz X'teyiz, görev: ..."*
- Bir karar verildiğinde ilgili bölüm güncellenir ve `docs/adr/` klasörüne bir **ADR** (Architecture Decision Record, yani "mimari karar kaydı") eklenir.

> ✅ **Karar (ADR-005):** Antigravity'nin repo kökündeki `AGENTS.md`, `GEMINI.md` ve `.agents/rules/*.md` dosyalarını otomatik keşfettiği doğrulandı. Tek doğru kaynak (single source of truth) olarak repo kökünde **`AGENTS.md`** kullanıyoruz.

---

## 2. Yapay zekâ ajanı (Gemini Neon) için çalışma kuralları

> **AJAN, BU BÖLÜMÜ HER OTURUMDA UYGULA.**

### 2.1 Projenin asıl amacı: öğretmek

Bu projede amaç sadece çalışan bir yazılım değil, **Osman'ın mikroservis mimarisini, dağıtık sistemleri, veritabanı tasarımını ve yeni dilleri (Go, Rust, C#) gerçekten öğrenmesi**dir. Bu yüzden:

1. **Yeni bir kavram ilk kez geçtiğinde** (ör. "outbox pattern", "consumer group", "idempotency"), kod yazmadan önce **3-6 cümlelik sade Türkçe açıklama** yap. İngilizce terimi koru, yanına parantez içinde Türkçe anlamını yaz.
2. **Her önemli adımın / PR'ın / oturumun sonunda** (her küçük soru-cevapta değil) şu iki kısa bölümü yaz:
   - **Az önce ne yaptık? (sade özet):** Teknik jargona boğmadan, gündelik benzetmeyle "şu an ne inşa ettik ve neden önemli?" bilgisini 3–5 maddede anlat ki Osman hiçbir adımı kaçırmadan tam kavrasın.
   - `### Bu adımda öğrendiğin kavramlar` (madde madde, kısa)
   - *(Not: "Kendini test et" soruları her adımda sorulmaz; yalnızca Osman özellikle isterse eklenir.)*
   - *(Faz sonu belgesi: Her faz tamamlandığında `docs/KALKAN_Proje_ve_Mulakat_Ozeti.docx` dosyası şişirmeden, yalnızca o fazın özeti, ölçümleri ve mülakat notlarıyla güncellenir.)*
3. **Küçük adımlarla ilerle.** Bir görevde en fazla bir servisin bir özelliğine dokun. Dev bir "her şeyi yaz" çıktısı üretme.
4. **Önce plan, sonra kod.** Kod yazmadan önce 5-10 maddelik plan göster ve onay bekle (basit düzeltmeler hariç).
5. Osman "bunu kendim yazacağım" derse **kodu yazma**; sadece ipucu, iskelet ve kontrol listesi ver.

### 2.2 Türkçe yorum satırı kuralı

- Kod içindeki **isimler İngilizce** olur (değişken, fonksiyon, sınıf, tablo adları). Bu sektör standardıdır.
- **Yorum satırları Türkçe** olur, ama **her satıra değil, sadece önemli yerlere** yazılır.
- "Önemli yer" şunlardır:
  - Bir tasarım kararının **nedeni** (neden bu yöntem, alternatif neydi)
  - **Eşzamanlılık** (concurrency, yani aynı anda çalışan işler), kilitler, yarış durumları (race condition)
  - **Transaction** (işlem bütünlüğü) sınırları
  - Kafka **offset commit** (mesajı "okundu" işaretleme) zamanı, tekrar deneme (retry), DLQ
  - **Idempotency** (aynı mesaj iki kez gelirse sonucun değişmemesi)
  - Güvenlik ile ilgili satırlar
  - Matematik/sinyal işleme formülleri (FFT, dB dönüşümü vb.)
  - Performans için yapılan "akıllıca" ama ilk bakışta anlaşılmayan şeyler
- Yorumlarda şu **etiketleri** kullan:

| Etiket | Anlamı | Örnek |
|---|---|---|
| `[NEDEN]` | Bu kararın gerekçesi | `// [NEDEN] Mesajı DB'ye yazmadan Kafka'ya basmıyoruz, çünkü...` |
| `[DİKKAT]` | Kolayca bozulabilecek, hassas yer | `# [DİKKAT] Bu sıra değişirse aynı alarm iki kez üretilir` |
| `[ÖĞREN]` | Burada bir kavram var, araştırmaya değer | `// [ÖĞREN] Bu "cache-aside" kalıbıdır` |
| `[FORMÜL]` | Matematik/sinyal formülü açıklaması | `// [FORMÜL] Güç (dB) = 10 * log10(|X|^2)` |
| `[TODO-OSMAN]` | Osman'ın kendisinin yazması gereken kısım | `// [TODO-OSMAN] Greedy algoritmanın döngüsünü sen yaz` |

Örnekler için bkz. [Ek C](#ek-c--türkçe-yorum-örnekleri).

### 2.3 Belirsizlikte çoktan seçmeli sor

Ajan **emin olmadığı** veya **birden fazla makul yol** olan her noktada **kendi başına karar vermez**. Şu formatla sorar ve **cevap bekler**:

```markdown
### 🔀 Karar gerekiyor: <konu>

**Bağlam:** <1-3 cümle: neden bu karar şimdi gerekiyor>

| Seçenek | Ne demek (sade Türkçe) | Artısı | Eksisi | Öğrenme değeri |
|---|---|---|---|---|
| A | ... | ... | ... | Düşük/Orta/Yüksek |
| B | ... | ... | ... | ... |
| C | ... | ... | ... | ... |

**Önerim:** B, çünkü <gerekçe>.
**Seçimin?** (A / B / C / başka bir şey)
```

Karar verildikten sonra ajan `docs/adr/ADR-XXX-<konu>.md` dosyasını [Ek A](#ek-a--adr-şablonu) şablonuyla oluşturur.

### 2.4 Dokunulmaz alanlar

- `contracts/` klasörü (`.proto` dosyaları, olay şemaları): Bunlar servisler arası **sözleşmedir**. Ajan bunları **Osman'ın açık onayı olmadan değiştirmez**. Değişiklik gerekiyorsa önce Bölüm 2.3 formatıyla sorar.
- Var olan **testleri silmez**, testi geçirmek için testi "gevşetmez".
- **Migration** (veritabanı şema değişikliği) dosyaları bir kez uygulandıktan sonra **düzenlenmez**; yeni migration eklenir.
- Gizli bilgileri (şifre, token) koda yazmaz; `.env.example` + ortam değişkeni kullanır.

### 2.5 Kapsam dışı (ajan bunları yazmayı reddeder)

Bkz. [Bölüm 18](#18-etik-ve-kapsam-sınırları). Kısaca: **Gerçek RF yayını, karıştırma (jamming) sinyali üretip donanıma gönderme, hedefleme ve gerçek askeri protokol/spesifikasyon** yoktur. Jamming **sadece simülasyon verisinde** vardır.

### 2.6 Antigravity modlarının bu projede kullanımı

> Not: Bu modların adları ve plan kısıtları ürün yeni olduğu için değişebilir.

| Mod | Bu projede ne zaman |
|---|---|
| **Orchestrator (Neon)** | Varsayılan mod. Tek servis üzerinde günlük geliştirme |
| **/swarm** | Birbirinden bağımsız servislerin **iskeletlerini** ve **testlerini** paralel üretmek. Koordinatör Neon, işçiler daha hafif model. Doğrulayıcı ajan testleri koşar |
| **/boost** | Takılınan zor hata: yarış durumu, Kafka mesaj kaybı, sinyal işleme hatası. "İkinci görüş" olarak |
| **/teamwork** | Faz sonlarında büyük refactor veya dokümantasyon toparlama |

**Kural:** Çekirdek algoritmalar (optimizasyon, anomali skoru, füzyon mantığı) ve `contracts/` **ajanlara toplu yazdırılmaz.** Bunlar Osman ile birlikte, adım adım yazılır.

### 2.7 Git, GitHub ve Pull Request (PR) çalışma akışı

Bu proje tek kişiyle geliştirilse de **gerçek ekip disiplini** ile yönetilir:

1. **Ana dal koruması (`main`):** `main` dalı her zaman çalışan ve temiz sürümü tutar. İlk kurulumdan sonra `main`'e doğrudan `git push` yapılmaz; her değişiklik bir **Pull Request (PR)** üzerinden birleştirilir.
2. **Dal (branch) adlandırma:** Her görev için `main`'den kısa ömürlü bir dal açılır:
   - `feat/<konu>` — yeni özellik veya servis (ör. `feat/faz0-infra`, `feat/signal-sim`)
   - `fix/<konu>` — hata düzeltmesi
   - `docs/<konu>` — dokümantasyon ve ADR kayıtları (ör. `docs/faz0-adrs`)
   - `chore/<konu>` — altyapı, CI, bakım işleri
3. **Commit mesajları (Conventional Commits):** Kısa ve standart biçimde yazılır:
   - Örnek: `feat(sensor-ingest): add MinIO claim-check writer`, `docs(adr): record Faz 0 decisions`
4. **Pull Request (PR) akışı:**
   - Küçük ve odaklı PR aç (bir PR = bir faz adımı veya bir servis özelliği).
   - PR açıklamasında **Ne değişti · Neden · Nasıl test edildi · İlgili ADR/FR** maddeleri yer alır.
   - GitHub Actions CI kontrolleri (derleme, test, gizli anahtar taraması) yeşil olmadan birleştirilmez.
   - **Self-review (kendi kodunu inceleme):** Osman `Files changed` sekmesinden farkları (diff) okur; anlamadığı kodu `main`'e birleştirmez.
   - **Squash and merge** ile temiz geçmiş korunur ve birleşen dal silinir.
5. **Planlama takibi (GitHub Issues & Milestones):** Her faz bir **Milestone** (`Faz 0`, `Faz 1`, ... `MVP-1`), faz içindeki somut işler küçük **Issue**'lar olarak açılır; PR açıklamasına `Closes #<no>` yazarak otomatik kapanır.

---

## 3. Proje özeti

### 3.1 Problem

Sahadaki birlikler telsizlerle haberleşir. Arazi (dağ, bina) sinyali keser. Ayrıca biri bilerek **karıştırma (jamming)** yaparsa bazı birimler ağdan kopar. Bugün bu iki problem genelde ayrı ayrı ele alınır:

- **Spektrum izleme** ekipleri sinyalleri dinler, karıştırmayı fark eder.
- **Ağ planlama** ekipleri röle telsizlerinin nereye konacağını önceden planlar.

Arada otomatik bir köprü yoktur. Karıştırma fark edildiğinde ağın yeniden planlanması yavaştır ve elle yapılır.

### 3.2 Çözüm

KALKAN, bu iki dünyayı tek platformda birleştirir:

```
ALGILA  ─────────────►  KARAR VER  ─────────────►  YENİDEN YAPILANDIR
(spektrumda jamming     (etkilenen bölgeyi ve       (röle telsizlerinin yeni
 tespiti, YOLO ile)      birimleri hesapla)          konumlarını öner, simüle et)
```

### 3.3 Modüller

| Modül | Adı | Ne yapar | Öncelik |
|---|---|---|---|
| **A** | KALKAN-SPEKTRUM | Sentetik radyo sinyallerini işler, spektrogram üretir, YOLO ile sinyalleri bulur, modülasyon sınıflandırır, jamming şüphesini tespit eder, alarm üretir | 1 (ilk yapılır, tek başına da tamamlanmış bir üründür) |
| **B** | RÖLE-İKİZ | Senaryo, birimler ve arazi üzerinde sinyal kapsamasını hesaplar, röle yerleşimini optimize eder, planı ağ simülasyonunda dener | 2 |
| **C** | (isteğe bağlı) TDL-PLAN veya KOPUKAĞ | Ağ katmanını derinleştirme | 3 |

### 3.4 Kapsam içi / kapsam dışı

| Kapsam içi ✅ | Kapsam dışı ❌ |
|---|---|
| Sentetik (yapay) sinyal üretimi ve işlenmesi | Gerçek RF yayını yapmak |
| Jamming **tespiti** | Jamming **üretip yayınlamak**, karşı-tedbir uygulamak |
| Röle yerleşimi optimizasyonu, simülasyon | Gerçek askeri telsiz protokolleri, şifreleme, Link-16 gibi spesifikasyonlar |
| Açık veri setleri (RadioML, TorchSig, OpenStreetMap, SRTM) | Gizli/kurum içi veri |
| Kurgusal telsiz profilleri | Gerçek cihazların gizli parametreleri |
| İsteğe bağlı: RTL-SDR ile **sadece dinleme** | Hedefleme, atış kontrolü |

### 3.5 Bu projeyle öğrenilecek ana beceriler

- Mikroservis mimarisi: servis sınırları, database-per-service, senkron/asenkron haberleşme
- Olay güdümlü mimari (event-driven architecture): Kafka, outbox, saga, idempotency
- Veritabanı tasarımı: ER modelleme, normalizasyon, PostGIS (konumsal veri), zaman serisi
- Diller: Java (Spring Boot), Go, Rust, C# (.NET), Python
- Yapay zekâ: YOLO ile nesne tespiti (spektrogram üzerinde), sınıflandırma, anomali tespiti, optimizasyon, (ileri seviye) pekiştirmeli öğrenme
- Altyapı: Docker, Kubernetes, Helm, CI/CD
- Gözlemlenebilirlik: Prometheus, Grafana, OpenTelemetry, dağıtık iz takibi

---

## 4. Alan sözlüğü

| Terim | Sade Türkçe açıklama |
|---|---|
| **RF** (Radio Frequency) | Radyo frekansı; telsiz, Wi-Fi, GSM gibi kablosuz sinyallerin genel adı |
| **IQ verisi** (In-phase / Quadrature) | Radyo sinyalinin bilgisayardaki ham hâli. Her an için iki sayı (I ve Q) tutulur; birlikte karmaşık sayı (complex number) oluşturur |
| **Örnekleme hızı** (sample rate) | Saniyede kaç IQ örneği alındığı. Ör: 2 MS/s = saniyede 2 milyon örnek |
| **Merkez frekans** (center frequency) | Dinlenen frekans bandının ortası. Ör: 433 MHz |
| **Bant genişliği** (bandwidth) | Aynı anda dinlenen frekans aralığının genişliği |
| **FFT** (Fast Fourier Transform) | Zaman içindeki sinyali frekans bileşenlerine ayıran hızlı matematiksel yöntem |
| **Spektrogram** | Sinyalin "zaman × frekans × güç" resmi. Yatay eksen frekans, dikey eksen zaman, renk güç. **YOLO bu resmin üzerinde çalışır** |
| **SNR** (Signal-to-Noise Ratio) | Sinyalin gürültüye oranı, dB cinsinden. Düşük SNR = sinyal gürültüde kayboluyor |
| **dB / dBm** | Logaritmik güç birimleri. dBm = 1 miliwatt'a göre güç |
| **Modülasyon** | Bilginin radyo dalgasına "yüklenme" biçimi. Ör: FM, AM, BPSK, QPSK, 16-QAM |
| **Jamming** (karıştırma) | Bir frekansı güçlü gürültü veya sahte sinyalle doldurup haberleşmeyi engelleme |
| **Röle** (relay) | Sinyali alıp yeniden ileten ara telsiz. Dağın arkasındaki birimi ağa bağlamak için kullanılır |
| **Yol kaybı** (path loss) | Sinyalin vericiden alıcıya giderken kaybettiği güç (dB) |
| **Kapsama** (coverage) | Bir vericinin sinyalinin yeterince güçlü ulaştığı alan |
| **Görüş hattı** (LoS, Line of Sight) | Verici ile alıcı arasında engel olmaması durumu |
| **KPI** (Key Performance Indicator) | Temel performans göstergesi. Ör: bağlı birim oranı, ortalama gecikme |
| **Dijital ikiz** (digital twin) | Gerçek bir sistemin bilgisayardaki canlı kopyası |
| **COP** (Common Operational Picture) | Ortak durum resmi; herkesin aynı haritada aynı durumu görmesi |
| **Sensör** (bu projede) | Spektrumu dinleyen sanal (veya ileride gerçek) alıcı noktası |

---

## 5. Teknoloji yığını — "Bu nedir, nerede kullanıyoruz?"

Her teknoloji için: **ne olduğu**, **gündelik benzetme**, **bu projede nerede kullanıldığı** ve **alternatifler**.

### 5.1 Haberleşme teknolojileri

#### Apache Kafka
- **Nedir:** Dağıtık bir **olay akış platformu** (event streaming platform). Servisler birbirine doğrudan mesaj atmak yerine Kafka'daki **topic**lere (konu kanallarına) mesaj yazar, ilgilenen servisler bu kanalları okur.
- **Benzetme:** Bir haber ajansı. Muhabir (producer, üretici) haberi ajansa verir; gazeteler (consumer, tüketici) istedikleri kategoriyi takip eder. Muhabir hangi gazetenin okuyacağını bilmez. Haberler bir süre arşivde kalır; geç kalan gazete geri dönüp okuyabilir.
- **Temel kavramlar:**
  - **Topic:** Mesaj kanalı. Ör: `ew.jamming.detected.v1`
  - **Partition:** Topic'in paralel işlenebilen parçaları. Aynı **key**'e (anahtar) sahip mesajlar hep aynı partition'a gider, yani **sırası korunur**
  - **Offset:** Mesajın partition içindeki sıra numarası. Tüketici "en son nereye kadar okudum" bilgisini offset ile tutar
  - **Consumer group:** Aynı işi yapan tüketici kopyalarının grubu. Kafka partition'ları grup üyelerine paylaştırır, böylece yük dağılır
  - **Retention:** Mesajların ne kadar süre saklanacağı
  - **KRaft:** Kafka'nın ZooKeeper olmadan çalışma modu (yeni ve önerilen)
- **Bu projede nerede:** Servisler arası **tüm olaylar**: spektrogram hazır, sinyal tespit edildi, jamming şüphesi, birim konumu değişti, yeniden planlama istendi, plan önerildi. Tam liste: [Bölüm 8](#8-olay-akışı-ve-kafka-topic-kataloğu).
- **Neden Kafka:** Bir olayı birden fazla servis dinleyebilir (ör. jamming olayını hem `alert-svc` hem `mission-orchestrator` dinler), olaylar saklanır ve tekrar oynatılabilir (replay), yük artınca tüketici eklenebilir.
- **Alternatifler:** RabbitMQ, NATS JetStream, Redpanda (Kafka uyumlu). Karar: [D-01](#d-01-mesaj-altyapısı).

#### Schema Registry (şema kayıt servisi)
- **Nedir:** Kafka mesajlarının yapısını (şemasını) merkezi olarak saklayan ve uyumluluğunu kontrol eden servis.
- **Benzetme:** Resmi form şablonları dairesi. Herkes formu bu şablona göre doldurur; şablon değişirse eski formlar da okunabilir mi diye kontrol edilir.
- **Bu projede nerede:** Tüm Kafka olaylarının Protobuf şemaları burada kayıtlı olur. Bir servis şemayı bozacak şekilde değiştirirse yayın reddedilir.
- **Alternatifler:** Apicurio Registry, Confluent Schema Registry. Karar: [D-02](#d-02-olay-şema-formatı-ve-registry).

#### gRPC + Protocol Buffers (Protobuf)
- **Nedir:** gRPC, servislerin birbirinin fonksiyonunu **ağ üzerinden, hızlı ve tipli** çağırmasını sağlayan bir RPC (Remote Procedure Call, yani "uzaktan fonksiyon çağırma") çatısıdır. Protobuf ise mesajların yapısını tanımlayan ve onları çok küçük ikili (binary) biçimde paketleyen dildir.
- **Benzetme:** Kafka "mektup bırakmak"sa, gRPC "telefonla arayıp hemen cevap almak"tır.
- **Bu projede nerede:**
  - `signal-sim` → `sensor-ingest`: IQ verisi **gRPC streaming** (sürekli akış) ile gönderilir
  - `detector-svc` → `classifier-svc`: anlık sınıflandırma istekleri
  - `mission-orchestrator` → `propagation-svc` / `netsim-svc`: hesaplama istekleri
  - Servisler arası **senkron sorgular** (cevabı hemen gereken çağrılar)
- **Kafka mı gRPC mi? Kuralı:**
  - "Bir şey **oldu**, ilgilenen duysun" → **Kafka** (olay)
  - "Bana **şimdi** şunu hesapla/söyle" → **gRPC** (istek-cevap)

#### REST (HTTP + JSON)
- **Nedir:** Web'in klasik API stili. `GET /scenarios/42` gibi adreslerle JSON veri alınıp verilir.
- **Bu projede nerede:** **Dış dünyaya** açılan API'ler (arayüz → API Gateway → servisler). Tarayıcı gRPC'yi doğrudan kolayca konuşamadığı için arayüz tarafında REST kullanılır.

#### WebSocket / SignalR
- **Nedir:** Sunucunun tarayıcıya **anlık** veri itebildiği kalıcı bağlantı. SignalR, .NET'in bunu kolaylaştıran kütüphanesidir.
- **Bu projede nerede:** Yeni alarm ve birim konumu güncellemelerini arayüze sayfa yenilemeden göndermek (`alert-svc` SignalR hub'ı).

### 5.2 Veri depolama teknolojileri

#### PostgreSQL
- **Nedir:** Güçlü, açık kaynak **ilişkisel veritabanı** (relational database). Veriyi tablolarda tutar, tablolar arası ilişkiler kurar, SQL ile sorgulanır, **ACID** garantisi verir (işlemler ya tam olur ya hiç olmaz).
- **Bu projede nerede:** Her servisin **kendi** veritabanı (database-per-service, bkz. [9.2](#92-database-per-service-her-servise-kendi-veritabanı)).

#### PostGIS
- **Nedir:** PostgreSQL'e **konumsal veri** (spatial data) yeteneği ekleyen eklenti. Nokta, çizgi, çokgen saklar; "bu nokta bu alanın içinde mi", "en yakın 5 röle noktası hangisi" gibi sorguları hızlı yapar.
- **Bu projede nerede:** Birim konumları, arazi sınırları, röle aday noktaları, jamming etki alanları (`scenario-db`), sensör konumları (`spectrum-db`).

#### TimescaleDB
- **Nedir:** PostgreSQL'e **zaman serisi** (time series, yani zamana göre sürekli akan veri) yeteneği ekleyen eklenti. Veriyi zamana göre otomatik parçalara böler (**hypertable**), eski veriyi sıkıştırır, zaman aralığı sorgularını hızlandırır.
- **Bu projede nerede:** Spektrogram kayıtları, tespitler, anomali skorları (`spectrum-db`), birim konum geçmişi (`scenario-db`).
- **Alternatifler:** InfluxDB, ClickHouse. Karar: [D-10](#d-10-zaman-serisi-veritabanı).

#### Redis
- **Nedir:** Veriyi **RAM'de (bellekte)** tutan, çok hızlı bir **anahtar-değer deposu** (key-value store). Disk tabanlı veritabanından yüzlerce kat hızlı okunur, ama kalıcı ana kayıt yeri olarak kullanılmaz.
- **Benzetme:** Masanın üstündeki not kâğıdı. Arşiv dolabı (PostgreSQL) güvenilir ama yavaş; not kâğıdı hızlı ama geçici.
- **Bu projede nerede (somut kullanım kalıpları):**

| Kalıp (pattern) | Ne demek | Projede nerede | Redis komutu |
|---|---|---|---|
| **Konumsal önbellek** | Son konumları hızlı sorgulamak | `telemetry-gateway` birimlerin son konumunu yazar; arayüz "bu dairenin içindeki birimler" diye sorar | `GEOADD`, `GEOSEARCH` |
| **Cache-aside** (yan önbellek) | Önce Redis'e bak, yoksa DB'den oku ve Redis'e koy | `scenario-svc` sık okunan senaryo detayları | `GET`, `SET ... EX` |
| **Tekrar engelleme** (deduplication) | Aynı alarmı 60 sn içinde ikinci kez üretme | `alert-svc` | `SET key NX EX 60` |
| **Dağıtık kilit** (distributed lock) | Aynı senaryo için aynı anda iki yeniden planlama başlamasın | `mission-orchestrator` | `SET lock:... NX PX 30000` |
| **Kayan pencere istatistiği** | Son N dakikanın ortalama gücünü tutmak | `anomaly-svc` bant bazlı taban çizgisi | `HINCRBYFLOAT`, `EXPIRE` |
| **Hız sınırlama** (rate limiting) | Bir kullanıcının dakikada en fazla X istek atabilmesi | `api-gateway` | `INCR` + `EXPIRE` |

- Anahtar tasarımı: [9.7](#97-redis-anahtar-tasarımı).
- **Alternatifler:** Valkey (Redis'in açık kaynak çatalı). Karar: [D-09](#d-09-redis-mi-valkey-mi).

#### MinIO (nesne deposu, object storage)
- **Nedir:** Büyük dosyaları (resim, model, ham veri) saklayan, Amazon S3 ile uyumlu açık kaynak depo.
- **Benzetme:** Depo. Kafka'da büyük koli taşınmaz; koli depoya konur, Kafka mesajında sadece "koli şu rafta" yazar. Buna **claim-check pattern** (emanet fişi kalıbı) denir.
- **Bu projede nerede:** Ham IQ blokları, spektrogram görüntüleri, eğitilmiş model dosyaları (`.onnx`), kapsama haritası çıktıları.

### 5.3 Servis geliştirme teknolojileri

| Teknoloji | Nedir | Projede nerede |
|---|---|---|
| **Java + Spring Boot** | Kurumsal dünyanın en yaygın backend çatısı | `spectrum-query-svc`, `scenario-svc`, `mission-orchestrator`, `api-gateway` |
| **Go** | Google'ın basit, hızlı, eşzamanlılığı (goroutine) güçlü dili | `telemetry-gateway` |
| **Rust** | Bellek güvenli, C kadar hızlı sistem dili | `sensor-ingest`, `dsp-svc` (Faz 7'de Python'dan Rust'a geçiş) |
| **C# + .NET** | Microsoft'un kurumsal çatısı; SignalR ile anlık bildirim | `alert-svc` |
| **Python** | Yapay zekâ ve bilimsel hesaplama dili | `signal-sim`, `detector-svc`, `classifier-svc`, `anomaly-svc`, `propagation-svc`, `optimizer-svc`, `unit-sim` |
| **C++** | ns-3 ağ simülatörünün dili | `netsim-svc` (isteğe bağlı, bkz. [D-06](#d-06-ağ-simülasyonu)) |
| **Flyway / Liquibase** | Veritabanı şema değişikliklerini sürümlü dosyalarla yöneten araç (migration) | Java servisleri |
| **Alembic** | Python için migration aracı | Python servislerinde DB varsa |
| **EF Core Migrations** | .NET migration aracı | `alert-svc` |

### 5.4 Yapay zekâ teknolojileri

| Teknoloji | Nedir | Projede nerede |
|---|---|---|
| **YOLO** | Tek geçişte nesne tespiti yapan derin öğrenme modeli. Resimde kutu (bounding box) çizer | `detector-svc`: Spektrogram resminde sinyal ve jamming kutuları |
| **PyTorch** | Derin öğrenme çatısı | Model eğitimi |
| **TorchSig** | Sentetik radyo sinyal verisi üreten kütüphane | `signal-sim`, eğitim verisi üretimi |
| **RadioML 2018.01A** | Açık modülasyon sınıflandırma veri seti (24 modülasyon) | `classifier-svc` eğitimi |
| **GNU Radio** | Açık kaynak sinyal işleme araç takımı | `signal-sim` (isteğe bağlı) |
| **ONNX + ONNX Runtime** | Modeli eğitildiği çatıdan bağımsız, taşınabilir biçime çevirip hızlı çalıştırma | Tüm çıkarım (inference) servisleri |
| **MLflow** | Deney takibi ve model kayıt defteri (model registry) | Eğitim deneyleri, model sürümleri |
| **Sionna RT** | Işın izleme (ray tracing) ile radyo yayılımı simülasyonu | `propagation-svc` (ileri seviye) |
| **OR-Tools / DEAP** | Optimizasyon ve genetik algoritma kütüphaneleri | `optimizer-svc` taban çizgisi |
| **Stable-Baselines3** | Hazır pekiştirmeli öğrenme algoritmaları (PPO, DQN) | `optimizer-svc` (Faz 8) |

### 5.5 Altyapı ve işletim teknolojileri

| Teknoloji | Nedir | Projede nerede |
|---|---|---|
| **Docker** | Uygulamayı bağımlılıklarıyla birlikte "kutuya" (container) koyar | Her servis bir Docker imajı |
| **Docker Compose** | Birden fazla container'ı tek dosyayla birlikte ayağa kaldırır | Yerel geliştirme ortamı (Faz 0-8) |
| **Kubernetes (K8s)** | Container'ları yöneten orkestrasyon sistemi: ölçekleme, yeniden başlatma, servis bulma | Faz 9 |
| **kind / k3d** | Kendi bilgisayarında küçük K8s kümesi | Faz 9 |
| **Helm** | K8s uygulamalarını paketleyen şablon sistemi | Faz 9 |
| **API Gateway** | Dış dünyadan gelen tüm isteklerin tek giriş kapısı; yönlendirme, kimlik kontrolü, hız sınırı | `api-gateway` |
| **Keycloak** | Kullanıcı girişi ve yetkilendirme sunucusu (OAuth2 / OpenID Connect, JWT token) | `identity` |
| **Prometheus** | Metrikleri (sayısal ölçümleri) toplayan sistem | Tüm servisler |
| **Grafana** | Metrik, log ve izleri görselleştiren panel | İzleme panoları |
| **OpenTelemetry** | Metrik, log ve iz (trace) üretmenin standart yolu | Tüm servisler |
| **Jaeger / Tempo** | Dağıtık iz (distributed trace) görüntüleyici: bir isteğin hangi servislerden geçtiğini gösterir | Faz 9 |
| **Loki** | Log toplama sistemi | Faz 9 |
| **Testcontainers** | Testlerde gerçek PostgreSQL/Kafka/Redis container'ı açan kütüphane | Entegrasyon testleri |
| **GitHub Actions** | Her commit'te otomatik derleme ve test (CI/CD) | Tüm repo |
| **k6** | Yük testi aracı | Faz 9 |

---

## 6. Mimari: büyük resim

### 6.1 Genel diyagram

```mermaid
flowchart LR
    subgraph EDGE["Veri Kaynakları (simülasyon)"]
        SIG["signal-sim<br/>(Python)"]
        USIM["unit-sim<br/>(Python)"]
    end

    subgraph MODA["Modül A — KALKAN-SPEKTRUM"]
        ING["sensor-ingest<br/>(Python → Rust)"]
        DSP["dsp-svc<br/>(Python → Rust)"]
        DET["detector-svc<br/>(Python, YOLO)"]
        CLS["classifier-svc<br/>(Python)"]
        ANO["anomaly-svc<br/>(Python)"]
        SPQ["spectrum-query-svc<br/>(Java)"]
        ALR["alert-svc<br/>(C# .NET)"]
    end

    subgraph MODB["Modül B — RÖLE-İKİZ"]
        TEL["telemetry-gateway<br/>(Go)"]
        SCN["scenario-svc<br/>(Java)"]
        ORC["mission-orchestrator<br/>(Java)"]
        PRP["propagation-svc<br/>(Python)"]
        OPT["optimizer-svc<br/>(Python)"]
        NET["netsim-svc<br/>(C++ / Python)"]
    end

    subgraph INFRA["Altyapı"]
        K[("Kafka")]
        R[("Redis")]
        M[("MinIO")]
    end

    subgraph FRONT["Giriş"]
        UI["c2-ui<br/>(harita arayüzü)"]
        GW["api-gateway"]
        IDP["identity<br/>(Keycloak)"]
    end

    SIG -- "gRPC stream (IQ)" --> ING
    ING -- "ham blok" --> M
    ING -- "iq.blocks" --> K
    K --> DSP
    DSP -- "spektrogram" --> M
    DSP -- "frames" --> K
    K --> DET
    DET -- "gRPC" --> CLS
    DET -- "detections" --> K
    K --> ANO
    ANO -- "jamming.detected" --> K
    K --> SPQ
    K --> ALR
    ALR --- R

    USIM -- "gRPC (konum)" --> TEL
    TEL -- "units.positions" --> K
    TEL --- R
    K --> SCN
    K --> ORC
    ORC --- R
    ORC -- "gRPC" --> PRP
    ORC -- "gRPC" --> OPT
    ORC -- "gRPC" --> NET
    ORC -- "plan.proposed" --> K

    UI -- "REST / WebSocket" --> GW
    GW --> IDP
    GW --> SPQ
    GW --> SCN
    GW --> ALR
```

### 6.2 Mimari ilkeler

1. **Database-per-service (her servise kendi veritabanı):** Hiçbir servis başka bir servisin veritabanına doğrudan bağlanmaz. Veri gerekiyorsa API ile sorar ya da olayı dinleyip kendi kopyasını tutar.
2. **Olay önce, çağrı sonra:** Bir şey olduğunda olay (Kafka) yayınlanır. Senkron çağrı (gRPC) sadece "cevabı şimdi lazım" durumlarında kullanılır.
3. **Akıllı uç noktalar, aptal borular** (smart endpoints, dumb pipes): İş mantığı servislerde olur, Kafka sadece taşır.
4. **Donanımdan bağımsızlık:** Veri kaynağı servisleri (`signal-sim`, `unit-sim`) sistemin geri kalanıyla aynı sözleşmeyle konuşur. İleride gerçek sensöre geçmek, sadece bu servisi değiştirmek demektir.
5. **Her olay idempotent işlenir:** Aynı olay iki kez gelirse sonuç değişmez.
6. **Önce çalışsın, sonra hızlansın:** Performans kritik servisler önce Python ile yazılır, ölçülür, sonra Rust ile yeniden yazılıp karşılaştırılır.
7. **Sözleşme önce** (contract-first): Kod yazmadan önce `.proto` ve olay şemaları yazılır.

### 6.3 Servis özet tablosu

| # | Servis | Dil | Modül | Sorumluluk (tek cümle) | Veritabanı | Dinlediği | Yayınladığı |
|---|---|---|---|---|---|---|---|
| 1 | `signal-sim` | Python | A | Sentetik IQ verisi ve senaryoya göre jammer üretir | — | — | gRPC stream |
| 2 | `sensor-ingest` | Python → Rust | A | IQ akışını alır, MinIO'ya yazar, olay basar | — (MinIO) | gRPC | `spectrum.iq.blocks.v1` |
| 3 | `dsp-svc` | Python → Rust | A | FFT ile spektrogram üretir | — (MinIO) | `spectrum.iq.blocks.v1` | `spectrum.frames.v1` |
| 4 | `detector-svc` | Python | A | Spektrogramda YOLO ile sinyal/jammer kutuları bulur | — | `spectrum.frames.v1` | `spectrum.detections.v1` |
| 5 | `classifier-svc` | Python | A | Tespit edilen sinyalin modülasyonunu sınıflandırır | — | gRPC | (cevap) |
| 6 | `anomaly-svc` | Python | A | Bant bazlı anomali skoru, jamming şüphesi | Redis | `spectrum.detections.v1` | `ew.jamming.detected.v1` |
| 7 | `spectrum-query-svc` | Java | A | Spektrum verisini saklar ve sorgu API'si sunar | `spectrum-db` | `spectrum.*`, `ew.*` | — |
| 8 | `alert-svc` | C# | A | Kural motoru, alarm yaşam döngüsü, anlık bildirim | `alert-db`, Redis | `ew.*`, `planning.*` | `alerts.raised.v1` |
| 9 | `unit-sim` | Python | B | Hareket eden sanal birimler üretir | — | — | gRPC |
| 10 | `telemetry-gateway` | Go | B | Konum akışını doğrular, Redis'e ve Kafka'ya yazar | Redis | gRPC | `units.positions.v1` |
| 11 | `scenario-svc` | Java | B | Senaryo, birim, telsiz, arazi, plan kayıtları | `scenario-db` | `units.positions.v1`, `planning.*` | `scenario.*` (outbox) |
| 12 | `mission-orchestrator` | Java | B | Yeniden planlama iş akışını (saga) yönetir | `orchestrator-db`, Redis | `ew.jamming.detected.v1`, `planning.replan.requested.v1` | `planning.plan.*` |
| 13 | `propagation-svc` | Python | B | Kapsama / yol kaybı hesaplar | — (MinIO) | gRPC | — |
| 14 | `optimizer-svc` | Python | B | Röle yerleşimini optimize eder | `optimizer-db` (veya MLflow) | gRPC | — |
| 15 | `netsim-svc` | C++ / Python | B | Planı ağ simülasyonunda dener, KPI döner | — | gRPC | — |
| 16 | `api-gateway` | Java | Ortak | Dış istekleri yönlendirir, token doğrular, hız sınırı | Redis | — | — |
| 17 | `identity` | Keycloak | Ortak | Kullanıcı ve rol yönetimi | kendi DB'si | — | — |
| 18 | `c2-ui` | React veya Flutter Web | Ortak | Harita üzerinde ortak durum resmi | — | REST, WebSocket | — |

> **Not:** 18 parça çok gibi görünebilir. Fazlara bölündüğü için her an sadece 2-3 tanesi üzerinde çalışılır ([Bölüm 13](#13-yol-haritası-fazlar)).

---

## 7. Servislerin detaylı tanımı

Her servis için aynı şablon: **Sorumluluk · Girdiler · Çıktılar · Veri · Önemli tasarım noktaları · Öğretilecek kavramlar**.

### 7.1 Modül A — KALKAN-SPEKTRUM

#### 7.1.1 `signal-sim` (Python)
- **Sorumluluk:** Gerçek bir sensör gibi davranarak sentetik IQ verisi üretir.
- **Girdiler:** YAML senaryo dosyası. Ör: "Sensör S1, merkez 433 MHz, 2 MS/s; t=30 sn'de QPSK sinyali başlar; t=60 sn'de 433.2 MHz'de geniş bant gürültü jammer'ı başlar".
- **Çıktılar:** `sensor-ingest`'e **gRPC client streaming** ile IQ blokları.
- **Önemli noktalar:**
  - Üretilen her sinyal için **etiket** (ground truth, yani "doğru cevap") ayrı bir dosyaya yazılır. Bu etiketler hem YOLO eğitim verisi hem de sistemin doğruluğunu ölçmek için kullanılır.
  - Gürültü seviyesi (SNR) senaryodan ayarlanabilir.
  - Birden fazla sensör aynı anda simüle edilebilir.
- **Öğretilecek kavramlar:** IQ verisi, örnekleme, gRPC streaming, geri basınç (backpressure).

#### 7.1.2 `sensor-ingest` (önce Python, Faz 7'de Rust)
- **Sorumluluk:** IQ akışını alır, sabit boyutlu bloklara böler, ham bloğu MinIO'ya yazar, Kafka'ya **sadece referans** içeren olay basar (claim-check).
- **Girdi:** gRPC `StreamIq` çağrısı.
- **Çıktı:** `spectrum.iq.blocks.v1` olayı (`sensorId`, `blockId`, `startTs`, `sampleRate`, `centerFreq`, `objectKey`).
- **Önemli noktalar:**
  - Kafka mesaj **key**'i = `sensorId`. Böylece aynı sensörün blokları **sırayla** işlenir.
  - MinIO'ya yazma başarılı olmadan olay basılmaz.
- **Öğretilecek kavramlar:** Claim-check pattern, partition key, sıralama garantisi.

#### 7.1.3 `dsp-svc` (önce Python, Faz 7'de Rust)
- **Sorumluluk:** IQ bloğundan **STFT** (Short-Time Fourier Transform, yani kısa zaman pencerelerinde FFT) ile spektrogram üretir.
- **Çıktı:** Spektrogram görüntüsü (PNG veya `.npy` tensör) MinIO'ya; `spectrum.frames.v1` olayı Kafka'ya.
- **Önemli noktalar:** FFT boyutu, pencere fonksiyonu (window function, ör. Hann), örtüşme (overlap) ve güç ölçeği (dB) parametreleri **yapılandırılabilir** olmalı; YOLO'nun eğitildiği parametrelerle **aynı** olmak zorunda.
- **Öğretilecek kavramlar:** FFT, pencereleme, dB ölçeği, CPU-yoğun iş yükü, Python vs Rust performans ölçümü (benchmark).

#### 7.1.4 `detector-svc` (Python, YOLO)
- **Sorumluluk:** Spektrogram üzerinde YOLO çalıştırır. Her kutu = bir sinyalin **zaman aralığı × frekans aralığı**.
- **Sınıflar (ilk sürüm):** `signal` (dar bant sinyal), `wideband_noise` (geniş bant gürültü, jammer adayı), `sweep` (frekans tarayan sinyal, jammer adayı), `burst` (kısa patlama).
- **Çıktı:** `spectrum.detections.v1` (her kutu için `tStart`, `tEnd`, `fLowHz`, `fHighHz`, `label`, `confidence`, `modelVersion`).
- **Önemli noktalar:**
  - Piksel koordinatı → gerçek zaman/frekans dönüşümü burada yapılır ve **test edilir**.
  - `signal` etiketli kutular için `classifier-svc`'ye gRPC ile modülasyon sorulur; sonuç olaya eklenir.
  - Model ONNX Runtime ile yüklenir; model sürümü olayda taşınır.
- **Öğretilecek kavramlar:** Nesne tespiti, IoU, mAP, piksel-gerçek dünya koordinat dönüşümü, model sürümleme.

#### 7.1.5 `classifier-svc` (Python)
- **Sorumluluk:** Kutunun IQ kesitini alıp modülasyon sınıfı döner (ör. BPSK, QPSK, 16QAM, FM, AM).
- **Model:** RadioML 2018.01A / TorchSig ile eğitilmiş CNN (veya ResNet).
- **Arayüz:** gRPC `Classify(ClassifyRequest) returns (ClassifyResponse)`.
- **Öğretilecek kavramlar:** Senkron servis çağrısı, zaman aşımı (timeout), devre kesici (circuit breaker): sınıflandırıcı çökerse dedektör ne yapar?

#### 7.1.6 `anomaly-svc` (Python)
- **Sorumluluk:** Her sensör ve frekans bandı için "normal" enerji seviyesini öğrenir (taban çizgisi, baseline), sapmayı skorlar. Belirli koşullar sağlanırsa **jamming şüphesi** olayı yayınlar.
- **İlk sürüm kuralı (sezgisel):** `wideband_noise` veya `sweep` tespiti **ve** bant enerjisinin taban çizgisinden ≥ X dB yüksek olması **ve** bunun ≥ Y saniye sürmesi.
- **İleri sürüm:** Otokodlayıcı (autoencoder) ile öğrenilmiş anomali skoru.
- **Durum (state):** Kayan pencere istatistikleri Redis'te.
- **Çıktı:** `ew.jamming.detected.v1` (`sensorId`, `fLowHz`, `fHighHz`, `score`, `firstSeen`, `evidenceDetectionIds[]`).
- **Öğretilecek kavramlar:** Durumlu akış işleme (stateful stream processing), pencereleme, yanlış alarm (false positive) dengesi.

#### 7.1.7 `spectrum-query-svc` (Java, Spring Boot)
- **Sorumluluk:** Spektrum olaylarını dinleyip `spectrum-db`'ye yazar; arayüz için sorgu API'si sunar.
- **API örnekleri:** `GET /sensors`, `GET /sensors/{id}/detections?from=&to=`, `GET /jamming-events?active=true`.
- **Önemli noktalar:**
  - Tüketici **idempotent**: Aynı `eventId` ikinci kez gelirse tekrar yazmaz (`processed_event` tablosu veya `UNIQUE` kısıtı).
  - **CQRS** (Command Query Responsibility Segregation, yani "yazma ve okuma tarafını ayırma") fikrinin basit bir örneğidir: Bu servis sadece okuma modeli tutar.
- **Öğretilecek kavramlar:** Spring Boot, JPA, Kafka consumer, idempotency, Flyway, TimescaleDB hypertable, CQRS.

#### 7.1.8 `alert-svc` (C#, .NET)
- **Sorumluluk:** Gelen olayları **kurallara** göre alarma çevirir. Alarm yaşam döngüsünü yönetir: `OPEN → ACKNOWLEDGED → RESOLVED`. Arayüze SignalR ile anlık bildirim gönderir.
- **Önemli noktalar:**
  - Tekrar engelleme (dedup) Redis ile.
  - Alarm oluşturma ve `alerts.raised.v1` olayını yayınlama **outbox pattern** ile yapılır ([9.6](#96-outbox-tablosu-ve-neden-gerekli)).
- **Öğretilecek kavramlar:** C# ve ASP.NET Core, EF Core, SignalR, outbox pattern, durum makinesi (state machine).

### 7.2 Modül B — RÖLE-İKİZ

#### 7.2.1 `unit-sim` (Python)
- **Sorumluluk:** Senaryodaki birimleri harita üzerinde yol/arazi boyunca hareket ettirir; konumlarını `telemetry-gateway`'e gönderir.
- **Öğretilecek kavramlar:** Basit hareket modeli, koordinat sistemleri (WGS84, enlem/boylam).

#### 7.2.2 `telemetry-gateway` (Go)
- **Sorumluluk:** Konum akışını alır, doğrular (geçersiz koordinat, çok hızlı sıçrama), Redis GEO'ya son konumu yazar, `units.positions.v1` olayını basar.
- **Önemli noktalar:** Her bağlantı için bir goroutine; Kafka'ya toplu (batch) yazma; yük artınca geri basınç.
- **Öğretilecek kavramlar:** Go dili, goroutine, channel, context ile iptal, batch üretimi, Redis GEO.

#### 7.2.3 `scenario-svc` (Java, Spring Boot)
- **Sorumluluk:** Sistemin "ana kayıt defteri": senaryolar, arazi alanları, birimler, telsiz profilleri, röle aday noktaları, planlar ve KPI'lar. Konum geçmişini de saklar.
- **API örnekleri:** `POST /scenarios`, `GET /scenarios/{id}`, `POST /scenarios/{id}/units`, `GET /scenarios/{id}/plans`, `POST /plans/{id}/approve`.
- **Öğretilecek kavramlar:** Zengin ilişkisel model, PostGIS sorguları, outbox, cache-aside (Redis), sayfalama (pagination).

#### 7.2.4 `mission-orchestrator` (Java)
- **Sorumluluk:** Yeniden planlama sürecini **saga** olarak yönetir.
- **Saga nedir?** Birden fazla servise yayılan uzun bir iş akışı. Tek bir veritabanı transaction'ı olamayacağı için her adım ayrı yapılır; bir adım başarısız olursa telafi (compensation) adımı çalışır.
- **Akış:**
  1. `ew.jamming.detected.v1` gelir
  2. Redis kilidi alınır (aynı senaryo için tek planlama)
  3. `scenario-svc`'den etkilenen bölgedeki birimler sorulur
  4. `propagation-svc`'den jamming dikkate alınarak kapsama hesaplatılır
  5. `optimizer-svc`'den yeni röle yerleşimi istenir
  6. `netsim-svc` ile plan denenir, KPI alınır
  7. `planning.plan.proposed.v1` yayınlanır (insan onayı beklenir)
  8. Herhangi bir adım zaman aşımına uğrarsa saga `FAILED` olur, `planning.plan.failed.v1` yayınlanır
- **Veri:** `orchestrator-db` içinde saga durum tablosu.
- **Öğretilecek kavramlar:** Saga (orkestrasyon türü), durum makinesi, zaman aşımı, dağıtık kilit, korelasyon kimliği (correlationId).

#### 7.2.5 `propagation-svc` (Python)
- **Sorumluluk:** Verici konumları + arazi + (varsa) jamming alanı → her birim için alınan sinyal gücü ve bağlantı var/yok matrisi.
- **Kademeli yaklaşım** (bkz. [D-05](#d-05-radyo-yayılım-modeli)): Basit log-distance modeli → arazi yükseklikli görüş hattı → Sionna RT.

#### 7.2.6 `optimizer-svc` (Python)
- **Sorumluluk:** K tane röleyi aday noktalara yerleştirip **bağlı birim oranını** en üst düzeye çıkarır, röle sayısını en aza indirir.
- **Algoritma kademeleri:**
  1. Rastgele yerleşim (karşılaştırma için en kötü taban)
  2. Greedy (açgözlü): Her adımda en çok birim bağlayan noktayı seç
  3. Genetik algoritma
  4. (Faz 8) Pekiştirmeli öğrenme (PPO/DQN)
- **Kural:** Her algoritma aynı test senaryolarında çalıştırılıp sonuçlar tablo olarak kaydedilir.
- **Not:** Greedy ve genetik algoritmanın çekirdek döngüsü `[TODO-OSMAN]` olarak Osman tarafından yazılır.

#### 7.2.7 `netsim-svc` (C++ ns-3 veya Python)
- **Sorumluluk:** Önerilen topolojide trafik simüle edip gecikme, paket kaybı ve bağlantı oranı KPI'larını döner.
- Bkz. [D-06](#d-06-ağ-simülasyonu).

### 7.3 Ortak servisler

- **`api-gateway`:** `/api/spectrum/**` → `spectrum-query-svc`, `/api/scenarios/**` → `scenario-svc`, `/api/alerts/**` → `alert-svc`. JWT doğrulama, Redis ile hız sınırı, korelasyon kimliği ekleme.
- **`identity` (Keycloak):** Roller: `viewer` (sadece izler), `operator` (alarm onaylar, plan onaylar), `admin` (senaryo ve kural yönetir).
- **`c2-ui`:** Harita (MapLibre/Leaflet), sensörler, birimler, jamming bölgeleri, öneri planı (eski ve yeni röle konumları), canlı alarm paneli, spektrogram görüntüleyici.

---

## 8. Olay akışı ve Kafka topic kataloğu

### 8.1 Topic adlandırma kuralı

`<alan>.<varlık>.<olay>.v<sürüm>` → ör. `ew.jamming.detected.v1` (ew = electronic warfare, elektronik harp)

### 8.2 Topic kataloğu

| Topic | Üretici | Tüketici(ler) | Key | Retention (saklama) | Açıklama |
|---|---|---|---|---|---|
| `spectrum.iq.blocks.v1` | sensor-ingest | dsp-svc | sensorId | 1 saat | Ham IQ bloğu referansı (claim-check) |
| `spectrum.frames.v1` | dsp-svc | detector-svc | sensorId | 6 saat | Spektrogram hazır |
| `spectrum.detections.v1` | detector-svc | anomaly-svc, spectrum-query-svc | sensorId | 7 gün | Tespit kutuları (+ modülasyon) |
| `ew.jamming.detected.v1` | anomaly-svc | alert-svc, mission-orchestrator, spectrum-query-svc | sensorId | 30 gün | Jamming şüphesi |
| `ew.jamming.cleared.v1` | anomaly-svc | alert-svc, mission-orchestrator | sensorId | 30 gün | Jamming bitti |
| `units.positions.v1` | telemetry-gateway | scenario-svc, c2-ui (gateway üzerinden) | unitId | 1 gün | Birim konumu |
| `scenario.changed.v1` | scenario-svc (outbox) | mission-orchestrator | scenarioId | 7 gün | Senaryo güncellendi |
| `planning.replan.requested.v1` | c2-ui / scenario-svc | mission-orchestrator | scenarioId | 7 gün | Elle yeniden planlama isteği |
| `planning.plan.proposed.v1` | mission-orchestrator | scenario-svc, alert-svc | scenarioId | 30 gün | Yeni plan önerisi |
| `planning.plan.failed.v1` | mission-orchestrator | alert-svc | scenarioId | 30 gün | Planlama başarısız |
| `planning.plan.approved.v1` | scenario-svc (outbox) | mission-orchestrator, c2-ui | scenarioId | 30 gün | Operatör planı onayladı |
| `alerts.raised.v1` | alert-svc (outbox) | (bildirim, ileride) | alertId | 30 gün | Alarm oluştu |
| `<topic>.dlq` | herhangi bir tüketici | (inceleme) | — | 14 gün | **DLQ** (Dead Letter Queue, yani "işlenemeyen mesaj kutusu") |

### 8.3 Ortak olay zarfı (event envelope)

Her olay aynı dış yapıda taşınır:

| Alan | Tip | Açıklama |
|---|---|---|
| `eventId` | UUID | Olayın benzersiz kimliği (idempotency için) |
| `eventType` | string | Ör: `ew.jamming.detected` |
| `schemaVersion` | int | Şema sürümü |
| `occurredAt` | timestamp (UTC) | Olayın gerçekleştiği an |
| `producer` | string | Üreten servis adı |
| `correlationId` | UUID | Aynı iş akışına ait tüm olayları bağlayan kimlik |
| `causationId` | UUID | Bu olaya sebep olan önceki olayın kimliği |
| `payload` | Protobuf mesajı | Asıl içerik |

> 🔀 Zarf için kendi formatımız mı, yoksa **CloudEvents** standardı mı? Bkz. [D-02](#d-02-olay-şema-formatı-ve-registry).

### 8.4 Ana akış: Jamming tespiti → yeniden planlama

```mermaid
sequenceDiagram
    autonumber
    participant SIM as signal-sim
    participant ING as sensor-ingest
    participant DSP as dsp-svc
    participant DET as detector-svc
    participant ANO as anomaly-svc
    participant ALR as alert-svc
    participant ORC as mission-orchestrator
    participant SCN as scenario-svc
    participant PRP as propagation-svc
    participant OPT as optimizer-svc
    participant NET as netsim-svc
    participant UI as c2-ui

    SIM->>ING: IQ akışı (gRPC stream)
    ING-->>DSP: spectrum.iq.blocks.v1
    DSP-->>DET: spectrum.frames.v1
    DET-->>ANO: spectrum.detections.v1 (wideband_noise)
    ANO->>ANO: Taban çizgisiyle karşılaştır (Redis)
    ANO-->>ALR: ew.jamming.detected.v1
    ANO-->>ORC: ew.jamming.detected.v1
    ALR->>UI: SignalR: yeni alarm
    ORC->>ORC: Redis kilidi al
    ORC->>SCN: Etkilenen birimler? (gRPC)
    SCN-->>ORC: Birim listesi
    ORC->>PRP: Kapsama hesapla (jamming dahil)
    PRP-->>ORC: Bağlantı matrisi
    ORC->>OPT: Röle yerleşimi öner
    OPT-->>ORC: Yeni konumlar
    ORC->>NET: Planı simüle et
    NET-->>ORC: KPI (bağlı oran, gecikme)
    ORC-->>SCN: planning.plan.proposed.v1
    ORC-->>ALR: planning.plan.proposed.v1
    ALR->>UI: SignalR: plan önerisi hazır
    UI->>SCN: POST /plans/{id}/approve
    SCN-->>ORC: planning.plan.approved.v1 (outbox)
```

### 8.5 Hata yönetimi kuralları

| Durum | Ne yapılır |
|---|---|
| Geçici hata (DB anlık kapalı) | Üstel geri çekilmeyle (exponential backoff) en fazla N kez tekrar dene |
| Kalıcı hata (bozuk mesaj) | Mesajı `<topic>.dlq`'ya taşı, logla, devam et |
| Aynı olay iki kez geldi | `eventId` kontrolüyle yok say (idempotent tüketici) |
| Senkron çağrı cevap vermiyor | Zaman aşımı + devre kesici; saga ise `FAILED` durumuna geçer |
| Offset commit zamanı | **İşlem başarıyla bittikten sonra** commit (at-least-once, yani "en az bir kez" teslim) |

---

## 9. Veritabanı tasarımı (öğrenerek)

> Bu bölüm hem tasarımın kendisi hem de **nasıl tasarlandığının dersidir.** Ajan, veritabanı ile ilgili her görevde önce ilgili kavramı açıklar, sonra Osman ile birlikte ER diyagramını adım adım çizer.

### 9.1 Temel kavramlar

| Kavram | Sade Türkçe | Örnek (bu projeden) |
|---|---|---|
| **Entity** (varlık) | Hakkında bilgi tuttuğumuz "şey"; genelde bir tabloya dönüşür | `SENSOR`, `UNIT`, `PLAN` |
| **Attribute** (nitelik) | Varlığın özelliği; tablonun sütunu | `SENSOR.center_freq_hz` |
| **Primary Key (PK)** | Her satırı benzersiz tanımlayan sütun | `sensor.id` |
| **Foreign Key (FK)** | Başka bir tablonun PK'sına işaret eden sütun; ilişkiyi kurar | `sensor.site_id → sensor_site.id` |
| **Relationship** (ilişki) | İki varlığın nasıl bağlandığı | "Bir sensör sahasında çok sensör vardır" |
| **Cardinality** (çokluk) | İlişkinin sayısal türü: 1-1, 1-N, N-M | Aşağıda |
| **Junction table** (ara tablo) | N-M ilişkiyi iki 1-N ilişkiye bölen tablo | `UNIT_RADIO` |
| **Normalization** (normalleştirme) | Tekrarı ve tutarsızlığı önlemek için veriyi doğru tablolara bölme | Aşağıda |
| **Index** (dizin) | Sorguları hızlandıran yardımcı yapı (kitaptaki dizin gibi) | `detection(frame_id)` |
| **Constraint** (kısıt) | Veriye kural koyma: `NOT NULL`, `UNIQUE`, `CHECK` | `CHECK (f_low_hz < f_high_hz)` |
| **Transaction** (işlem) | Birlikte ya hep ya hiç yapılan işlemler | Alarm + outbox kaydı aynı transaction'da |
| **ACID** | Atomicity (bölünmezlik), Consistency (tutarlılık), Isolation (yalıtım), Durability (kalıcılık) | PostgreSQL garantileri |
| **Migration** | Şema değişikliğinin sürümlü dosyası | `V3__add_detection_table.sql` |

#### İlişki türleri

| Tür | Anlamı | Bu projeden örnek | Nasıl kurulur |
|---|---|---|---|
| **1-1** | Bir A'nın en fazla bir B'si var | Bir `DETECTION`'ın en fazla bir `CLASSIFICATION`'ı | B'de `UNIQUE` FK |
| **1-N** | Bir A'nın çok B'si var | Bir `SCENARIO`'nun çok `UNIT`'i | B'de FK |
| **N-M** | Çok A, çok B ile ilişkili | Bir birimde birden fazla telsiz profili olabilir, bir profil birçok birimde kullanılır | Ara tablo: `UNIT_RADIO` |

#### Mermaid ER diyagramındaki işaretler

| İşaret | Anlamı |
|---|---|
| `\|\|` | Tam olarak bir |
| `o\|` | Sıfır veya bir |
| `}o` / `o{` | Sıfır veya çok |
| `}\|` / `\|{` | Bir veya çok |

Örnek: `SCENARIO ||--o{ UNIT : icerir` → "Her birim tam olarak bir senaryoya aittir; bir senaryoda sıfır veya çok birim olabilir."

#### Normalizasyon (kısa)

- **1NF (Birinci Normal Form):** Her hücrede tek değer olur. Bir hücreye "433, 868, 915" gibi liste yazılmaz.
- **2NF:** Birleşik anahtarlı tablolarda her sütun anahtarın **tamamına** bağlıdır, sadece bir parçasına değil.
- **3NF:** Anahtar olmayan sütun başka bir anahtar olmayan sütuna bağlı olmaz. Ör: `unit` tablosunda `radio_tx_power` tutulmaz; o bilgi `radio_profile`'a aittir.
- **Bilinçli denormalizasyon:** Okuma hızı için bazen tekrar kabul edilir (ör. `spectrum-query-svc`'nin okuma modeli). Bu durumda ADR yazılır.

### 9.2 Database-per-service: her servise kendi veritabanı

| Veritabanı | Sahibi servis | Motor ve eklentiler | Ne tutar |
|---|---|---|---|
| `spectrum-db` | spectrum-query-svc | PostgreSQL + TimescaleDB + PostGIS | Sensörler, oturumlar, spektrogram kayıtları, tespitler, anomaliler |
| `alert-db` | alert-svc | PostgreSQL | Kurallar, alarmlar, onaylar, outbox |
| `scenario-db` | scenario-svc | PostgreSQL + PostGIS + TimescaleDB | Senaryo, arazi, birim, telsiz, röle adayları, planlar, konum geçmişi, outbox |
| `orchestrator-db` | mission-orchestrator | PostgreSQL | Saga durumları, adım kayıtları |
| `optimizer-db` | optimizer-svc | PostgreSQL (veya sadece MLflow) | Optimizasyon koşuları ve sonuçları |
| Redis | çeşitli | Redis | Geçici, hızlı veri ([9.7](#97-redis-anahtar-tasarımı)) |
| MinIO | çeşitli | S3 uyumlu | Büyük dosyalar |

> **Kural — servisler arası referans:** Farklı veritabanlarındaki tablolar arasında **FK kurulmaz**. Ör: `alert.source_event_id` sadece bir UUID'dir, başka bir veritabanına FK değildir. Buna **mantıksal referans** denir. Tutarlılık olaylarla sağlanır (eventual consistency, yani "sonunda tutarlılık").

> **Yerel geliştirmede kolaylık:** Faz 0-8'de tek bir PostgreSQL sunucusu içinde **ayrı veritabanları** (veya ayrı şemalar) kullanılabilir; her servisin kendi kullanıcısı olur ve başkasının veritabanına yetkisi olmaz. Bkz. [D-11](#d-11-yerelde-veritabanı-ayrımı).

### 9.3 Tasarım yöntemi (her yeni tablo için adım adım)

1. **Gereksinimden isimleri çıkar:** Gereksinim cümlelerindeki isimler (sensör, tespit, alarm) → aday entity'ler.
2. **Fiillerden ilişkileri çıkar:** "Sensör **üretir** oturum", "Tespit **aittir** kareye".
3. **Çokluğu sor:** "Bir sensörün kaç oturumu olabilir? Bir oturum kaç sensöre ait olabilir?"
4. **Nitelikleri yaz ve tiplerini seç:** `TEXT` mi `VARCHAR` mı, `TIMESTAMPTZ`, `DOUBLE PRECISION`, `geometry(Point, 4326)`...
5. **Normalize et:** 1NF → 2NF → 3NF kontrolü.
6. **Kısıtları ekle:** `NOT NULL`, `UNIQUE`, `CHECK`.
7. **Sorgulara göre index ekle:** "Bu tabloyu en çok hangi sorguyla okuyacağız?"
8. **ER diyagramını çiz** (Mermaid), gözden geçir.
9. **DDL'i** (Data Definition Language, yani `CREATE TABLE` komutları) migration dosyası olarak yaz.
10. **Test verisiyle 3-5 gerçek sorgu yaz**, `EXPLAIN ANALYZE` ile index'in kullanıldığını kontrol et.

### 9.4 ER diyagramları

#### 9.4.1 `spectrum-db`

```mermaid
erDiagram
    SENSOR_SITE ||--o{ SENSOR : barindirir
    SENSOR ||--o{ CAPTURE_SESSION : uretir
    CAPTURE_SESSION ||--o{ SPECTROGRAM_FRAME : icerir
    SPECTROGRAM_FRAME ||--o{ DETECTION : uzerinde_bulunur
    DETECTION ||--o| CLASSIFICATION : siniflandirilir
    MODEL_VERSION ||--o{ DETECTION : uretti
    MODEL_VERSION ||--o{ CLASSIFICATION : uretti
    SENSOR ||--o{ ANOMALY_EVENT : tetikler
    ANOMALY_EVENT ||--o{ ANOMALY_EVIDENCE : dayanir
    DETECTION ||--o{ ANOMALY_EVIDENCE : kanit_olur

    SENSOR_SITE {
        uuid id PK
        text name
        geometry location "Point 4326"
        double elevation_m
        timestamptz created_at
    }
    SENSOR {
        uuid id PK
        uuid site_id FK
        text code UK "ornek S1"
        text kind "simulated veya rtl_sdr"
        double center_freq_hz
        double sample_rate_hz
        double bandwidth_hz
        text status "active inactive"
    }
    CAPTURE_SESSION {
        uuid id PK
        uuid sensor_id FK
        timestamptz started_at
        timestamptz ended_at "null ise devam ediyor"
        text scenario_file "simulasyon senaryosu"
    }
    SPECTROGRAM_FRAME {
        uuid id PK
        uuid session_id FK
        timestamptz frame_start "hypertable zaman sutunu"
        int duration_ms
        double f_start_hz
        double f_end_hz
        int fft_size
        text object_key "MinIO adresi"
    }
    DETECTION {
        uuid id PK
        uuid frame_id FK
        uuid model_version_id FK
        uuid source_event_id UK "idempotency"
        text label "signal wideband_noise sweep burst"
        timestamptz t_start
        timestamptz t_end
        double f_low_hz
        double f_high_hz
        double confidence
    }
    CLASSIFICATION {
        uuid id PK
        uuid detection_id FK,UK "1-1 iliski"
        uuid model_version_id FK
        text modulation "BPSK QPSK 16QAM FM"
        double confidence
    }
    MODEL_VERSION {
        uuid id PK
        text task "detection classification"
        text name
        text version
        text artifact_uri
        jsonb metrics "mAP accuracy"
        timestamptz registered_at
    }
    ANOMALY_EVENT {
        uuid id PK
        uuid sensor_id FK
        uuid source_event_id UK
        text kind "jamming_suspected"
        double f_low_hz
        double f_high_hz
        double score
        timestamptz first_seen
        timestamptz cleared_at
    }
    ANOMALY_EVIDENCE {
        uuid anomaly_id PK,FK
        uuid detection_id PK,FK
    }
```

**Tablo açıklamaları:**

| Tablo | Neden var? | Dikkat |
|---|---|---|
| `SENSOR_SITE` | Bir sahada (ör. tepe) birden fazla sensör olabilir; konum bilgisi tekrar etmesin diye ayrıldı (3NF) | `location` PostGIS noktası |
| `SENSOR` | Dinleme cihazı (sanal veya gerçek) | `code` insan dostu benzersiz kod |
| `CAPTURE_SESSION` | Bir sensörün belirli bir zaman aralığındaki kaydı | Simülasyon senaryosuyla bağlantı |
| `SPECTROGRAM_FRAME` | Tek bir spektrogram resmi. Görüntünün kendisi MinIO'da, burada sadece bilgisi | **TimescaleDB hypertable** (`frame_start`'a göre) |
| `DETECTION` | YOLO'nun bulduğu kutu, gerçek zaman/frekans birimleriyle | `source_event_id UNIQUE` ile tekrar yazma engellenir |
| `CLASSIFICATION` | Modülasyon sonucu | **1-1 ilişki örneği:** `detection_id` hem FK hem UNIQUE |
| `MODEL_VERSION` | Hangi sonucu hangi model üretti? (izlenebilirlik) | Modeli değiştirince eski sonuçlar karışmaz |
| `ANOMALY_EVENT` | Jamming şüphesi kaydı | `cleared_at` null ise aktif |
| `ANOMALY_EVIDENCE` | Bir anomalinin hangi tespitlere dayandığı | **N-M ilişki örneği**, birleşik PK |

#### 9.4.2 `scenario-db`

```mermaid
erDiagram
    SCENARIO ||--o{ TERRAIN_AREA : kapsar
    SCENARIO ||--o{ UNIT : icerir
    UNIT ||--o{ UNIT_RADIO : tasir
    RADIO_PROFILE ||--o{ UNIT_RADIO : kullanilir
    UNIT ||--o{ UNIT_POSITION : konum_gecmisi
    TERRAIN_AREA ||--o{ RELAY_CANDIDATE_SITE : barindirir
    SCENARIO ||--o{ JAMMING_ZONE : etkilenir
    SCENARIO ||--o{ PLAN : planlanir
    PLAN ||--o{ PLAN_RELAY_PLACEMENT : icerir
    RELAY_CANDIDATE_SITE ||--o{ PLAN_RELAY_PLACEMENT : secilir
    UNIT ||--o{ PLAN_RELAY_PLACEMENT : role_olarak_atanir
    PLAN ||--o| PLAN_KPI : olculur

    SCENARIO {
        uuid id PK
        text name
        text description
        text status "draft active archived"
        text created_by "Keycloak kullanici id"
        timestamptz created_at
        int version "iyimser kilit"
    }
    TERRAIN_AREA {
        uuid id PK
        uuid scenario_id FK
        text name
        geometry boundary "Polygon 4326"
        text dem_source "SRTM vb"
    }
    RADIO_PROFILE {
        uuid id PK
        text name UK "kurgusal profil"
        double freq_min_mhz
        double freq_max_mhz
        double tx_power_dbm
        double antenna_gain_dbi
        double rx_sensitivity_dbm
    }
    UNIT {
        uuid id PK
        uuid scenario_id FK
        text callsign "cagri adi"
        text unit_type "infantry vehicle relay command"
        boolean is_relay_capable
    }
    UNIT_RADIO {
        uuid unit_id PK,FK
        uuid radio_profile_id PK,FK
        text role "primary backup"
    }
    UNIT_POSITION {
        uuid unit_id FK
        timestamptz recorded_at "hypertable zaman sutunu"
        geometry location "Point 4326"
        double altitude_m
        double speed_mps
    }
    RELAY_CANDIDATE_SITE {
        uuid id PK
        uuid terrain_area_id FK
        geometry location "Point 4326"
        double elevation_m
        double max_mast_height_m
        boolean accessible
    }
    JAMMING_ZONE {
        uuid id PK
        uuid scenario_id FK
        uuid source_event_id UK
        geometry area "Polygon 4326"
        double f_low_hz
        double f_high_hz
        double severity
        timestamptz detected_at
        timestamptz cleared_at
    }
    PLAN {
        uuid id PK
        uuid scenario_id FK
        uuid saga_id "mantiksal referans"
        text trigger_type "jamming manual scenario_change"
        text algorithm "greedy ga ppo"
        text status "proposed approved rejected superseded"
        timestamptz created_at
        text approved_by
    }
    PLAN_RELAY_PLACEMENT {
        uuid id PK
        uuid plan_id FK
        uuid unit_id FK "role olan birim"
        uuid site_id FK
        double antenna_height_m
    }
    PLAN_KPI {
        uuid plan_id PK,FK
        double connected_ratio
        double avg_latency_ms
        double packet_loss_pct
        int relay_count
        double score
    }
```

**Öğretici noktalar:**

- **`UNIT_RADIO`** klasik bir **N-M ara tablosu**dur. Birleşik PK (`unit_id`, `radio_profile_id`) aynı birime aynı profilin iki kez eklenmesini engeller.
- **`PLAN_KPI`** 1-1'dir ve PK'sı aynı zamanda FK'dır. Neden ayrı tablo? Plan önce oluşur, KPI sonra hesaplanır; `PLAN` tablosunda boş sütunlar birikmesin diye ayrıldı. 🔀 Alternatif: KPI sütunlarını `PLAN` içine koymak. Bu da kabul edilebilir; ajan bunu Osman'a sorup ADR yazmalı.
- **`SCENARIO.version`**: **İyimser kilitleme** (optimistic locking). İki kişi aynı anda senaryoyu düzenlerse ikincisi "veri değişti" hatası alır.
- **`UNIT_POSITION`**: PK yok, çünkü zaman serisi. TimescaleDB hypertable olur; `(unit_id, recorded_at DESC)` index'i ile "bu birimin son konumları" sorgusu hızlanır.
- **`JAMMING_ZONE`**: `spectrum` tarafındaki olayın `scenario-db` içindeki **yerel kopyasıdır** (projection). FK yoktur; `source_event_id` mantıksal referanstır.

#### 9.4.3 `alert-db`

```mermaid
erDiagram
    ALERT_RULE ||--o{ ALERT : uretir
    ALERT ||--o{ ALERT_TRANSITION : gecmis
    ALERT {
        uuid id PK
        uuid rule_id FK
        uuid source_event_id UK
        text dedup_key
        text severity "info warning critical"
        text status "open acknowledged resolved"
        text title
        jsonb details
        timestamptz created_at
    }
    ALERT_RULE {
        uuid id PK
        text name UK
        text event_type "ew.jamming.detected"
        jsonb condition "ornek score buyuktur 0.8"
        text severity
        int dedup_window_sec
        boolean enabled
    }
    ALERT_TRANSITION {
        uuid id PK
        uuid alert_id FK
        text from_status
        text to_status
        text actor "kullanici veya system"
        text note
        timestamptz at
    }
    OUTBOX {
        uuid id PK
        text aggregate_type "alert"
        uuid aggregate_id
        text event_type
        bytea payload
        timestamptz created_at
        timestamptz published_at "null ise henuz yayinlanmadi"
    }
```

- **`ALERT_TRANSITION`**: Durum değişikliklerinin **denetim izi** (audit trail). "Kim, ne zaman onayladı?" sorusunun cevabı.
- **`OUTBOX`**: Diğer tablolarla FK ilişkisi yoktur; aşağıda açıklanmıştır.

#### 9.4.4 `orchestrator-db`

```mermaid
erDiagram
    SAGA ||--o{ SAGA_STEP : adimlari
    SAGA {
        uuid id PK
        uuid correlation_id UK
        uuid scenario_id "mantiksal referans"
        uuid trigger_event_id UK
        text state "started propagating optimizing simulating proposed failed"
        timestamptz started_at
        timestamptz updated_at
        timestamptz deadline_at
        text failure_reason
    }
    SAGA_STEP {
        uuid id PK
        uuid saga_id FK
        text step_name
        text status "pending ok failed timed_out"
        int attempt
        timestamptz started_at
        timestamptz finished_at
        jsonb result_summary
    }
```

### 9.5 Örnek DDL (fiziksel tasarım)

```sql
-- scenario-db / V1__init.sql
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE TABLE scenario (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name         TEXT NOT NULL,
    description  TEXT,
    status       TEXT NOT NULL DEFAULT 'draft'
                 CHECK (status IN ('draft', 'active', 'archived')),
    created_by   TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    version      INT NOT NULL DEFAULT 0          -- [ÖĞREN] iyimser kilitleme sayacı
);

CREATE TABLE radio_profile (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                TEXT NOT NULL UNIQUE,
    freq_min_mhz        DOUBLE PRECISION NOT NULL,
    freq_max_mhz        DOUBLE PRECISION NOT NULL,
    tx_power_dbm        DOUBLE PRECISION NOT NULL,
    antenna_gain_dbi    DOUBLE PRECISION NOT NULL DEFAULT 0,
    rx_sensitivity_dbm  DOUBLE PRECISION NOT NULL,
    CHECK (freq_min_mhz < freq_max_mhz)
);

CREATE TABLE unit (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id       UUID NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    callsign          TEXT NOT NULL,
    unit_type         TEXT NOT NULL,
    is_relay_capable  BOOLEAN NOT NULL DEFAULT false,
    UNIQUE (scenario_id, callsign)               -- [NEDEN] aynı senaryoda aynı çağrı adı iki kez olamaz
);

-- [ÖĞREN] N-M ilişki için ara tablo; birleşik PK tekrarı engeller
CREATE TABLE unit_radio (
    unit_id           UUID NOT NULL REFERENCES unit(id) ON DELETE CASCADE,
    radio_profile_id  UUID NOT NULL REFERENCES radio_profile(id),
    role              TEXT NOT NULL DEFAULT 'primary',
    PRIMARY KEY (unit_id, radio_profile_id)
);

CREATE TABLE unit_position (
    unit_id      UUID NOT NULL REFERENCES unit(id) ON DELETE CASCADE,
    recorded_at  TIMESTAMPTZ NOT NULL,
    location     geometry(Point, 4326) NOT NULL,  -- [ÖĞREN] 4326 = WGS84 enlem/boylam sistemi
    altitude_m   DOUBLE PRECISION,
    speed_mps    DOUBLE PRECISION
);
-- [ÖĞREN] Tabloyu zamana göre otomatik parçalara bölen TimescaleDB hypertable
SELECT create_hypertable('unit_position', 'recorded_at');
CREATE INDEX idx_unit_position_unit_time ON unit_position (unit_id, recorded_at DESC);
CREATE INDEX idx_unit_position_geo ON unit_position USING GIST (location); -- [ÖĞREN] konumsal index türü
```

**Örnek sorgular (öğrenme için):**

```sql
-- Bir jamming bölgesinin İÇİNDE kalan birimlerin son konumları
SELECT DISTINCT ON (p.unit_id) p.unit_id, u.callsign, p.recorded_at
FROM unit_position p
JOIN unit u ON u.id = p.unit_id
JOIN jamming_zone j ON j.scenario_id = u.scenario_id
WHERE j.id = :zoneId
  AND j.cleared_at IS NULL
  AND ST_Within(p.location, j.area)
ORDER BY p.unit_id, p.recorded_at DESC;

-- Bir birime en yakın 5 röle aday noktası (metre cinsinden mesafe)
SELECT r.id, ST_Distance(r.location::geography, :unitPoint::geography) AS distance_m
FROM relay_candidate_site r
ORDER BY r.location <-> :unitPoint
LIMIT 5;
```

### 9.6 Outbox tablosu ve neden gerekli?

**Problem (dual-write, yani "çift yazma" problemi):** `alert-svc` alarmı veritabanına yazar, sonra Kafka'ya olay basar. Veritabanı yazması başarılı olur ama Kafka'ya basmadan servis çökerse olay kaybolur. Tersini yaparsak da DB yazması başarısız olabilir.

**Çözüm (Transactional Outbox):**
1. Alarm kaydı **ve** `OUTBOX` kaydı **aynı transaction** içinde yazılır. İkisi ya birlikte olur ya hiç olmaz.
2. Ayrı bir "yayıncı" (relay) iş parçacığı `published_at IS NULL` olan outbox kayıtlarını okuyup Kafka'ya basar, sonra `published_at`'i doldurur.
3. Yayıncı çökse bile kayıt DB'de durduğu için sonra yeniden basılır. Aynı olay iki kez basılabilir; bu yüzden tüketiciler idempotenttir.

> 🔀 Yayıncı nasıl yapılsın? Bkz. [D-12](#d-12-outbox-yayıncısı).

### 9.7 Redis anahtar tasarımı

| Anahtar kalıbı | Tip | TTL (yaşam süresi) | Sahibi | Kullanım |
|---|---|---|---|---|
| `scn:{scenarioId}:units:geo` | GEO | — | telemetry-gateway | Birimlerin son konumu, alan sorgusu |
| `unit:{unitId}:last` | Hash | 5 dk | telemetry-gateway | Son konum detayları (hız, irtifa) |
| `cache:scenario:{id}` | String (JSON) | 10 dk | scenario-svc | Cache-aside |
| `alert:dedup:{ruleId}:{dedupKey}` | String | kurala göre | alert-svc | Tekrar alarm engelleme |
| `lock:replan:{scenarioId}` | String | 30 sn (yenilenir) | mission-orchestrator | Dağıtık kilit |
| `anom:base:{sensorId}:{bandBucket}` | Hash | 1 saat | anomaly-svc | Kayan ortalama ve varyans |
| `rl:{userId}:{minute}` | Counter | 60 sn | api-gateway | Hız sınırlama |

**Kurallar:**
- Redis'teki her veri **kaybolabilir** kabul edilir. Kaybolursa sistem yavaşlar ama **yanlış çalışmaz**.
- Her anahtarın tek bir sahibi servis vardır.
- Kilitler mutlaka TTL'li olur (servis çökerse kilit sonsuza kadar kalmasın).

### 9.8 Veri saklama (retention) politikası

| Veri | Sıcak (hızlı erişim) | Sıkıştırma | Silme |
|---|---|---|---|
| Ham IQ (MinIO) | 1 saat | — | 24 saat sonra (etiketli eğitim örnekleri hariç) |
| Spektrogram görüntüleri | 1 gün | — | 7 gün |
| `spectrogram_frame`, `detection` | 7 gün | 7 gün sonra (TimescaleDB) | 90 gün |
| `unit_position` | 1 gün | 1 gün sonra | 30 gün |
| Alarmlar, planlar | Süresiz | — | Arşivleme (isteğe bağlı) |

### 9.9 Veritabanı öğrenme alıştırmaları

Ajan bu alıştırmaları sırayla verir; Osman önce kendisi dener, sonra birlikte kontrol edilir.

1. `spectrum-db` diyagramına bakmadan, sadece Modül A gereksinimlerinden entity listesini çıkar.
2. `ANOMALY_EVIDENCE` tablosu olmasaydı anomali-tespit ilişkisini nasıl tutardın? Neden kötü olurdu?
3. `PLAN_KPI` bilgisini `PLAN` içine taşıyan alternatif ER diyagramını çiz. Artı/eksilerini yaz.
4. "Son 10 dakikada, S1 sensöründe, 430-436 MHz arasındaki tüm jamming adayı tespitleri" sorgusunu yaz ve hangi index'in gerektiğini bul.
5. `UNIT` tablosuna `radio_tx_power` eklemek neden 3NF'yi bozar?
6. Aynı `ew.jamming.detected` olayı iki kez gelirse `JAMMING_ZONE` tablosunda ne olur? Bunu engelleyen kısıt hangisi?

---

## 10. API ve mesaj sözleşmeleri

### 10.1 Protobuf örneği — olay

```protobuf
// contracts/proto/kalkan/ew/v1/jamming.proto
syntax = "proto3";

package kalkan.ew.v1;

import "google/protobuf/timestamp.proto";

// Jamming şüphesi tespit edildiğinde yayınlanır.
// Topic: ew.jamming.detected.v1  |  Key: sensor_id
message JammingDetected {
  string sensor_id = 1;
  double f_low_hz = 2;
  double f_high_hz = 3;
  double score = 4;                          // 0.0 - 1.0 arası şüphe skoru
  google.protobuf.Timestamp first_seen = 5;
  repeated string evidence_detection_ids = 6;
  string detector_model_version = 7;
}
```

### 10.2 Protobuf örneği — gRPC servisi

```protobuf
// contracts/proto/kalkan/planning/v1/optimizer.proto
syntax = "proto3";

package kalkan.planning.v1;

service RelayOptimizer {
  // Verilen kapsama matrisine göre röle yerleşimi önerir.
  rpc Optimize(OptimizeRequest) returns (OptimizeResponse);
}

message CandidateSite {
  string site_id = 1;
  double lat = 2;
  double lon = 3;
  double elevation_m = 4;
}

message OptimizeRequest {
  string scenario_id = 1;
  string correlation_id = 2;
  repeated string unit_ids = 3;
  repeated CandidateSite candidates = 4;
  int32 max_relays = 5;
  string algorithm = 6;                      // "greedy" | "ga" | "ppo"
  bytes coverage_matrix_ref = 7;             // MinIO referansı (claim-check)
}

message Placement {
  string site_id = 1;
  string relay_unit_id = 2;
  double antenna_height_m = 3;
}

message OptimizeResponse {
  repeated Placement placements = 1;
  double expected_connected_ratio = 2;
  double runtime_ms = 3;
}
```

### 10.3 Dış REST API (API Gateway üzerinden)

| Metot | Yol | Servis | Rol | Açıklama |
|---|---|---|---|---|
| GET | `/api/sensors` | spectrum-query | viewer | Sensör listesi |
| GET | `/api/sensors/{id}/detections?from&to&label` | spectrum-query | viewer | Tespitler |
| GET | `/api/jamming-events?active=true` | spectrum-query | viewer | Aktif jamming olayları |
| GET | `/api/frames/{id}/image` | spectrum-query | viewer | Spektrogram görüntüsü (MinIO'dan geçici link) |
| GET | `/api/alerts?status=open` | alert | viewer | Açık alarmlar |
| POST | `/api/alerts/{id}/ack` | alert | operator | Alarmı onayla |
| POST | `/api/alerts/{id}/resolve` | alert | operator | Alarmı kapat |
| POST | `/api/scenarios` | scenario | admin | Senaryo oluştur |
| GET | `/api/scenarios/{id}` | scenario | viewer | Senaryo detayı |
| POST | `/api/scenarios/{id}/units` | scenario | admin | Birim ekle |
| GET | `/api/scenarios/{id}/units/live` | scenario (Redis) | viewer | Canlı birim konumları |
| POST | `/api/scenarios/{id}/replan` | scenario | operator | Elle yeniden planlama |
| GET | `/api/scenarios/{id}/plans` | scenario | viewer | Planlar |
| POST | `/api/plans/{id}/approve` | scenario | operator | Planı onayla |
| WS | `/hubs/alerts` | alert (SignalR) | viewer | Canlı alarm ve plan bildirimleri |

Her REST API için `openapi.yaml` dosyası `contracts/openapi/` altında tutulur.

---

## 11. Gereksinimler

Etiketler: **FR** = Functional Requirement (fonksiyonel gereksinim, yani sistemin **ne yapacağı**), **NFR** = Non-Functional Requirement (fonksiyonel olmayan gereksinim, yani sistemin **nasıl** yapacağı: hız, güvenilirlik vb.). Öncelik: **M** = Must (olmazsa olmaz), **S** = Should (olmalı), **C** = Could (olsa iyi olur).

### 11.1 Fonksiyonel gereksinimler — Modül A

| ID | Gereksinim | Öncelik | Faz |
|---|---|---|---|
| FR-A01 | Sistem, YAML senaryo dosyasına göre en az 3 sensör için eşzamanlı sentetik IQ verisi üretebilmelidir | M | 1 |
| FR-A02 | Simülatör, üretilen her sinyal ve jammer için zaman/frekans etiketlerini (ground truth) kaydetmelidir | M | 1 |
| FR-A03 | Simülatör en az şu sinyal türlerini üretebilmelidir: BPSK, QPSK, 16QAM, FM, geniş bant gürültü, frekans tarama (sweep) | M | 1 |
| FR-A04 | `sensor-ingest`, IQ akışını sabit boyutlu bloklara bölüp MinIO'ya yazmalı ve referans olayı yayınlamalıdır | M | 1 |
| FR-A05 | `dsp-svc`, her bloktan yapılandırılabilir parametrelerle spektrogram üretmelidir | M | 3 |
| FR-A06 | `detector-svc`, spektrogram üzerinde en az 4 sınıfta (signal, wideband_noise, sweep, burst) tespit yapmalıdır | M | 4 |
| FR-A07 | Tespit kutuları piksel değil, gerçek zaman (UTC) ve frekans (Hz) birimleriyle yayınlanmalıdır | M | 4 |
| FR-A08 | `signal` etiketli tespitler için modülasyon sınıfı belirlenmelidir | S | 5 |
| FR-A09 | `anomaly-svc`, sensör ve bant bazında taban çizgisi tutmalı ve jamming şüphesi olayı üretmelidir | M | 5 |
| FR-A10 | Jamming sona erdiğinde `ew.jamming.cleared.v1` olayı yayınlanmalıdır | S | 5 |
| FR-A11 | Tüm tespitler hangi model sürümüyle üretildiği bilgisiyle saklanmalıdır | M | 4 |
| FR-A12 | Kullanıcı, sensör ve zaman aralığına göre tespitleri sorgulayabilmelidir | M | 2 |
| FR-A13 | Kullanıcı, bir tespitin üzerinde bulunduğu spektrogram görüntüsünü görebilmelidir | S | 6 |
| FR-A14 | `alert-svc`, kurallara göre alarm üretmeli; aynı kaynaktan gelen tekrar alarmları pencere süresi içinde birleştirmelidir | M | 6 |
| FR-A15 | Operatör alarmı onaylayabilmeli ve kapatabilmelidir; her durum değişikliği kim/ne zaman bilgisiyle saklanmalıdır | M | 6 |
| FR-A16 | Yeni alarmlar arayüze sayfa yenilemeden (anlık) iletilmelidir | M | 6 |
| FR-A17 | Admin, alarm kurallarını (eşik, önem derecesi, tekrar penceresi) arayüzden değiştirebilmelidir | C | 9 |

### 11.2 Fonksiyonel gereksinimler — Modül B

| ID | Gereksinim | Öncelik | Faz |
|---|---|---|---|
| FR-B01 | Admin; senaryo, arazi alanı, birim, telsiz profili ve röle aday noktası oluşturup düzenleyebilmelidir | M | 8 |
| FR-B02 | Bir birime birden fazla telsiz profili atanabilmelidir | S | 8 |
| FR-B03 | `unit-sim`, senaryodaki birimleri hareket ettirip konum akışı üretmelidir | M | 8 |
| FR-B04 | `telemetry-gateway`, geçersiz konumları (koordinat dışı, fiziksel olarak imkânsız hız) reddetmelidir | M | 8 |
| FR-B05 | Birimlerin canlı konumları haritada gösterilmelidir | M | 8 |
| FR-B06 | Birim konum geçmişi saklanmalı ve sorgulanabilmelidir | S | 8 |
| FR-B07 | `propagation-svc`, verilen vericiler ve arazi için her birimin bağlantı durumunu hesaplamalıdır | M | 9 |
| FR-B08 | Jamming bölgesi yayılım hesabına dahil edilmelidir (o bölgedeki alıcılar için ek gürültü) | M | 10 |
| FR-B09 | `optimizer-svc` en az iki algoritma (greedy, genetik) ile röle yerleşimi önermelidir | M | 9 |
| FR-B10 | Her algoritma aynı test senaryolarında karşılaştırılabilmeli ve sonuçlar kaydedilmelidir | M | 9 |
| FR-B11 | Jamming olayı geldiğinde etkilenen senaryo için otomatik yeniden planlama başlatılmalıdır | M | 10 |
| FR-B12 | Aynı senaryo için aynı anda birden fazla yeniden planlama çalışmamalıdır | M | 10 |
| FR-B13 | Önerilen plan, ağ simülasyonunda denenip KPI'larıyla birlikte sunulmalıdır | M | 10 |
| FR-B14 | Plan, operatör onayı olmadan "aktif" duruma geçmemelidir (insan döngüde, human-in-the-loop) | M | 10 |
| FR-B15 | Operatör, eski ve önerilen röle konumlarını haritada karşılaştırabilmelidir | S | 10 |
| FR-B16 | Pekiştirmeli öğrenme tabanlı optimizer, greedy ve genetik ile karşılaştırılmalıdır | C | 11 |

### 11.3 Fonksiyonel gereksinimler — Ortak

| ID | Gereksinim | Öncelik | Faz |
|---|---|---|---|
| FR-C01 | Tüm dış istekler API Gateway üzerinden geçmelidir | M | 12 |
| FR-C02 | Kullanıcılar Keycloak ile giriş yapmalı; viewer/operator/admin rolleri uygulanmalıdır | M | 12 |
| FR-C03 | Her istek ve olay bir korelasyon kimliği taşımalıdır | M | 0 |

### 11.4 Fonksiyonel olmayan gereksinimler (NFR)

> Sayısal hedefler **başlangıç tahminidir**. İlk ölçümden sonra gerçekçi değerlere göre güncellenir.

| ID | Kategori | Gereksinim | Ölçüm yöntemi |
|---|---|---|---|
| NFR-01 | Performans | IQ bloğunun alınmasından tespit olayının yayınlanmasına kadar geçen süre (uçtan uca gecikme) yerel ortamda p95 < 2 sn | OpenTelemetry iz süresi |
| NFR-02 | Performans | Jamming başlangıcından alarmın arayüze düşmesine kadar < 10 sn | Simülasyon etiketi vs alarm zamanı |
| NFR-03 | Performans | Rust `dsp-svc`, Python sürümüne göre en az 3 kat yüksek blok/sn işlemelidir | Benchmark raporu |
| NFR-04 | Doğruluk | YOLO tespit modeli sentetik test setinde mAP@0.5 ≥ 0.80 | Değerlendirme betiği |
| NFR-05 | Doğruluk | Jamming tespitinde yanlış alarm oranı < %5, kaçırma oranı < %10 (test senaryolarında) | Etiketlerle karşılaştırma |
| NFR-06 | Ölçeklenebilirlik | `detector-svc` kopya sayısı artırıldığında işlem hızı doğrusala yakın artmalıdır | Yük testi |
| NFR-07 | Güvenilirlik | Herhangi bir tüketici servis çöküp yeniden başladığında mesaj kaybı olmamalıdır | Kaos testi |
| NFR-08 | Güvenilirlik | Aynı olayın iki kez işlenmesi veri tekrarına yol açmamalıdır | Entegrasyon testi |
| NFR-09 | Güvenilirlik | `classifier-svc` çökerse `detector-svc` çalışmaya devam etmeli (modülasyonsuz tespit) | Kaos testi |
| NFR-10 | Gözlemlenebilirlik | Her servis `/health`, `/ready` ve Prometheus `/metrics` sunmalıdır | Otomatik kontrol |
| NFR-11 | Gözlemlenebilirlik | Bir yeniden planlama akışı tek bir iz (trace) olarak Jaeger/Tempo'da görülebilmelidir | Elle doğrulama |
| NFR-12 | Güvenlik | Gizli bilgiler koda ve repoya yazılmamalıdır | CI'da secret taraması |
| NFR-13 | Güvenlik | Tüm dış API'ler JWT ile korunmalıdır | Entegrasyon testi |
| NFR-14 | Taşınabilirlik | Tüm sistem tek komutla (`make up`) yerelde ayağa kalkmalıdır | README talimatı |
| NFR-15 | Test edilebilirlik | Her servisin çekirdek mantığı için birim test kapsamı ≥ %70 | CI raporu |
| NFR-16 | Bakım | Her servis kendi README'sine ve en az bir ADR'ye sahip olmalıdır | Gözden geçirme |
| NFR-17 | Sürdürülebilirlik | Sözleşme değişiklikleri geriye uyumlu olmalı (eski tüketiciler bozulmamalı) | Schema Registry uyumluluk kontrolü |

### 11.5 Kısıtlar (constraints)

- Sadece açık veri, sentetik veri ve simülasyon kullanılır.
- Gerçek RF yayını yapılmaz.
- Tüm bileşenler açık kaynak veya ücretsiz kullanılabilir olmalıdır.
- Model eğitimi için yerel GPU şart değildir; bulut not defterleri (Colab/Kaggle) kullanılabilir.

### 11.6 Varsayımlar (assumptions)

- Sentetik veriyle eğitilen model, gerçek veride performans kaybı yaşayabilir (domain shift, "alan kayması"). Bu bir **ölçülecek bulgu** olarak kabul edilir, başarısızlık olarak değil.
- Yayılım hesapları basitleştirilmiş modellerle başlar; gerçek dünya doğruluğu iddia edilmez.

---

## 12. Klasör yapısı

> 🔀 Monorepo mu polyrepo mu? Bkz. [D-15](#d-15-repo-yapısı). Aşağıdaki yapı **monorepo** önerisidir.

```
kalkan/
├── README.md                      # Proje vitrini: demo videosu, mimari, nasıl çalıştırılır
├── GEMINI.md                      # Ajan için yönlendirme: "docs/PROJE.md'yi oku"
├── AGENTS.md                      # (aynı yönlendirme, farklı araçlar için)
├── Makefile                       # make up / make down / make test / make proto
├── .env.example                   # Ortam değişkenleri şablonu (gerçek değer YOK)
├── .github/
│   └── workflows/                 # CI: servis bazlı derleme ve test
├── docs/
│   ├── PROJE.md                   # BU DOSYA
│   ├── adr/                       # Mimari karar kayıtları (ADR-001-...md)
│   ├── diagrams/                  # Mermaid ve C4 diyagramları
│   ├── db/                        # ER diyagramları ve veritabanı notları
│   ├── learning/                  # Öğrenme notları (kavram özetleri)
│   └── results/                   # Benchmark ve algoritma karşılaştırma tabloları
├── contracts/                     # ⚠️ SÖZLEŞMELER — onaysız değiştirilmez
│   ├── proto/kalkan/...           # .proto dosyaları
│   ├── openapi/                   # REST API tanımları
│   └── events/                    # Topic kataloğu (topics.yaml)
├── services/
│   ├── signal-sim/                # Python
│   ├── sensor-ingest/             # Python → Rust
│   ├── dsp-svc/                   # Python → Rust
│   ├── detector-svc/              # Python (YOLO, ONNX Runtime)
│   ├── classifier-svc/            # Python
│   ├── anomaly-svc/               # Python
│   ├── spectrum-query-svc/        # Java / Spring Boot
│   ├── alert-svc/                 # C# / .NET
│   ├── unit-sim/                  # Python
│   ├── telemetry-gateway/         # Go
│   ├── scenario-svc/              # Java / Spring Boot
│   ├── mission-orchestrator/      # Java / Spring Boot
│   ├── propagation-svc/           # Python
│   ├── optimizer-svc/             # Python
│   ├── netsim-svc/                # C++ (ns-3) veya Python
│   ├── api-gateway/               # Spring Cloud Gateway (veya Envoy config)
│   └── c2-ui/                     # React veya Flutter Web
├── ml/
│   ├── datasets/                  # Veri üretim betikleri (veri kendisi repoya girmez)
│   ├── training/                  # Eğitim not defterleri ve betikleri
│   └── evaluation/                # Değerlendirme betikleri
├── scenarios/                     # Simülasyon senaryoları (YAML)
├── deploy/
│   ├── compose/                   # docker-compose.yml (altyapı + servisler)
│   ├── k8s/                       # Kubernetes manifestleri
│   └── helm/                      # Helm chart'ları
└── tools/
    ├── load-test/                 # k6 betikleri
    └── chaos/                     # Kaos testi betikleri
```

**Her servisin içi (örnek: Java servisi):**

```
services/scenario-svc/
├── README.md                      # Ne yapar, nasıl çalışır, hangi olayları dinler/yayınlar
├── Dockerfile
├── build.gradle.kts
└── src/
    ├── main/java/.../
    │   ├── api/                   # REST/gRPC giriş noktaları
    │   ├── application/           # İş akışları (use case'ler)
    │   ├── domain/                # Varlıklar ve iş kuralları (çerçeveden bağımsız)
    │   ├── infrastructure/        # DB, Kafka, Redis bağlantıları
    │   └── config/
    ├── main/resources/db/migration/   # Flyway migration dosyaları
    └── test/                      # Birim + Testcontainers entegrasyon testleri
```

---

## 13. Yol haritası (fazlar)

Her faz: **Hedef · Yapılacaklar · Öğrenilecek kavramlar · Çıktı · Bitti tanımı (Definition of Done)**.

> Fazlar sırayla ilerler. Bir fazın "bitti tanımı" sağlanmadan sonrakine geçilmez.

### Faz 0 — Temel ve sözleşmeler

- **Hedef:** GitHub iş akışını, yerel altyapıyı ve ilk sözleşmeleri ayağa kaldırmak.
- **Yapılacaklar:**
  - Git & GitHub reposu kurulumu, `main` dal koruması, ilk PR akışı (Bölüm 2.7) ve Faz Milestone/Issue açılışı
  - ADR-001..ADR-005 (repo yapısı, mesaj altyapısı, şema formatı, yerel DB ayrımı, ajan kural dosyası) ve `AGENTS.md`
  - Monorepo iskeleti, `.gitignore`, `Makefile`, `.env.example`
  - `docker-compose.yml`: Kafka (KRaft), Apicurio Schema Registry, PostgreSQL (PostGIS + TimescaleDB, servis başına ayrı DB + kullanıcı), Redis, MinIO, Prometheus, Grafana
  - `contracts/`: Olay zarfı, Modül A olaylarının `.proto` dosyaları, `topics.yaml`
- **Öğrenilecek:** Git/PR akışı, Docker, Compose, Kafka temel kavramları (topic, partition, offset), Protobuf.
- **Bitti tanımı:** GitHub reposu ve ilk PR akışı çalışır; `make up` ile tüm altyapı ayağa kalkar; komut satırından bir topic'e mesaj yazılıp okunabilir; `.proto` dosyaları derlenir.

### Faz 1 — İlk veri akışı: `signal-sim` + `sensor-ingest` (Python)

- **Yapılacaklar:** Senaryo YAML formatı, sentetik sinyal üretimi, etiket kaydı, gRPC streaming, MinIO'ya yazma, `spectrum.iq.blocks.v1` yayınlama.
- **Öğrenilecek:** IQ verisi, gRPC streaming, claim-check, partition key.
- **Bitti tanımı:** 3 sensörlü senaryo çalışır; Kafka'da bloklar görünür; MinIO'da ham dosyalar ve etiket dosyası oluşur.

### Faz 2 — İlk Java servisi: `spectrum-query-svc` + `spectrum-db`

- **Yapılacaklar:** ER diyagramını Osman ile birlikte tamamlamak, Flyway migration'ları, Kafka tüketicisi, idempotency, sorgu API'si, Testcontainers testleri.
- **Öğrenilecek:** Spring Boot, JPA, Flyway, TimescaleDB, idempotent tüketici, CQRS.
- **Bitti tanımı:** Olaylar veritabanına yazılır; aynı olay iki kez gönderildiğinde tekrar kayıt oluşmaz (test ile kanıtlı); REST sorgusu çalışır.

### Faz 3 — Sinyal işleme: `dsp-svc` (Python)

- **Yapılacaklar:** STFT, dB ölçeği, spektrogram görüntüsü, parametrelerin yapılandırılması, `spectrum.frames.v1`.
- **Öğrenilecek:** FFT, pencereleme, CPU-yoğun servis tasarımı.
- **Bitti tanımı:** Spektrogramlarda simülatörün ürettiği sinyaller ve jammer'lar gözle görülür.

### Faz 4 — YOLO: veri seti, eğitim, `detector-svc`

- **Yapılacaklar:**
  - Simülatör etiketlerinden YOLO formatında etiket üretme (zaman/frekans → piksel kutusu)
  - Eğitim / doğrulama / test ayrımı (SNR seviyelerine göre dengeli)
  - Bulut not defterinde eğitim, MLflow ile deney takibi, ONNX'e dönüştürme
  - `detector-svc`: ONNX Runtime ile çıkarım, piksel → Hz/UTC dönüşümü, olay yayınlama
- **Öğrenilecek:** Nesne tespiti, veri seti hazırlama, IoU/mAP, model sürümleme, ONNX.
- **Bitti tanımı:** NFR-04 hedefine ulaşılır veya ulaşılamama nedeni raporlanır; SNR'ye göre doğruluk grafiği `docs/results/`'a eklenir.

### Faz 5 — `classifier-svc` + `anomaly-svc`

- **Yapılacaklar:** Modülasyon sınıflandırıcı (RadioML/TorchSig), gRPC servis, zaman aşımı + devre kesici; anomali kuralları, Redis'te kayan pencere, jamming olayları.
- **Öğrenilecek:** Senkron çağrıda dayanıklılık, durumlu akış işleme.
- **Bitti tanımı:** Senaryodaki jammer'lar tespit edilir; yanlış alarm/kaçırma oranları ölçülüp raporlanır (NFR-05).

### Faz 6 — `alert-svc` (C#) + ilk arayüz → **🎯 MVP-1: Modül A tamamlandı**

- **Yapılacaklar:** C# ile kural motoru, EF Core, outbox, Redis dedup, SignalR; `c2-ui` ilk sürüm: sensör haritası, alarm paneli, spektrogram görüntüleyici.
- **Öğrenilecek:** C#, ASP.NET Core, SignalR, outbox pattern, durum makinesi.
- **Bitti tanımı:** Simülatörde jammer başlatıldığında alarm 10 sn içinde arayüzde belirir (NFR-02); demo videosu çekilir.

### Faz 7 — Rust ile performans

- **Yapılacaklar:** `sensor-ingest` ve `dsp-svc`'yi Rust ile yeniden yaz; aynı sözleşme, aynı testler; Python sürümüyle benchmark.
- **Öğrenilecek:** Rust (sahiplik/ownership, borrow checker), async (tokio), FFT kütüphaneleri, performans ölçümü.
- **Bitti tanımı:** Sistemin geri kalanı hiçbir değişiklik yapılmadan Rust sürümüyle çalışır; benchmark tablosu yayınlanır (NFR-03).

### Faz 8 — Modül B temeli: `scenario-svc` + `unit-sim` + `telemetry-gateway` (Go)

- **Yapılacaklar:** `scenario-db` ER tasarımı (Osman ile), PostGIS, outbox, cache-aside; Go ile telemetri ağ geçidi, Redis GEO; harita üzerinde canlı birimler.
- **Öğrenilecek:** Go, goroutine/channel, PostGIS sorguları, N-M ilişkiler, iyimser kilitleme.
- **Bitti tanımı:** 50 sanal birim haritada canlı hareket eder; "bu alandaki birimler" sorgusu çalışır.

### Faz 9 — `propagation-svc` + `optimizer-svc` (taban algoritmalar)

- **Yapılacaklar:** Basit yayılım modeli → arazi yükseklikli görüş hattı; rastgele, greedy, genetik algoritma; karşılaştırma tablosu.
- **Öğrenilecek:** Radyo yayılımı temelleri, optimizasyon, deney tasarımı.
- **Bitti tanımı:** 3 test senaryosunda 3 algoritmanın sonuç tablosu `docs/results/`'ta.

### Faz 10 — `mission-orchestrator` (saga) + `netsim-svc` → **🎯 MVP-2: Kapalı döngü**

- **Yapılacaklar:** Saga durum makinesi, Redis kilidi, zaman aşımları, ağ simülasyonu, plan onay akışı, harita üzerinde eski ve yeni röle karşılaştırması.
- **Öğrenilecek:** Saga, dağıtık kilit, korelasyon, insan döngüde tasarım.
- **Bitti tanımı:** Jammer başlatıldığında otomatik plan önerilir, KPI'larıyla gösterilir, onaylanınca aktif olur. Bu akışın demo videosu çekilir.

### Faz 11 — Pekiştirmeli öğrenme optimizer (isteğe bağlı ama değerli)

- **Yapılacaklar:** Ortam (environment) tanımı, ödül fonksiyonu, PPO/DQN eğitimi, taban algoritmalarla karşılaştırma.
- **Bitti tanımı:** Karşılaştırma tablosu; RL daha iyi değilse bile **neden** olduğuna dair analiz.

### Faz 12 — Üretime hazırlık: Gateway, kimlik, Kubernetes, gözlemlenebilirlik

- **Yapılacaklar:** API Gateway, Keycloak, kind/k3d, Helm chart'ları, OpenTelemetry + Jaeger/Tempo + Loki, Grafana panoları, k6 yük testi, kaos testleri, GitHub Actions CI/CD.
- **Öğrenilecek:** K8s (Deployment, Service, ConfigMap, Secret, HPA), dağıtık izleme, kaos mühendisliği.
- **Bitti tanımı:** Sistem K8s üzerinde çalışır; bir yeniden planlama akışı tek iz olarak görülür (NFR-11); bir servis öldürüldüğünde veri kaybı olmaz (NFR-07).

### Faz 13 — Vitrin (portföy)

- README: üstte 60-90 sn demo videosu, mimari diyagram, "her servis neden bu dilde?" tablosu
- `docs/results/`: Tüm benchmark ve karşılaştırma tabloları
- "Bilinen sınırlamalar" bölümü (dürüstlük)
- Teknik yazı serisi taslakları (her MVP için bir yazı)

### Faz 14 — Modül C (isteğe bağlı)

TDL-PLAN (kurgusal zaman dilimli veri bağı simülatörü) veya KOPUKAĞ (kesintili ağlar için sakla-taşı-ilet mesajlaşma). Kapsamı MVP-2 sonrası ayrıca yazılır.

---

## 14. Test stratejisi

| Seviye | Ne test edilir | Araç | Nerede |
|---|---|---|---|
| **Birim testi** (unit test) | Tek fonksiyon/sınıf: piksel→Hz dönüşümü, dB hesabı, greedy algoritma, kural değerlendirme | JUnit, pytest, Go test, cargo test, xUnit | Her servis |
| **Entegrasyon testi** | Servis + gerçek DB/Kafka/Redis | Testcontainers | Her servis |
| **Sözleşme testi** (contract test) | Üretici ve tüketici aynı şemada anlaşıyor mu? | Schema Registry uyumluluk kontrolü, buf | CI |
| **Uçtan uca test** (E2E) | Senaryo: jammer başlat → alarm ve plan oluştu mu? | Python test betiği + Compose | `tests/e2e/` |
| **Doğruluk testi** | Model ve anomali doğruluğu, simülasyon etiketleriyle | Değerlendirme betikleri | `ml/evaluation/` |
| **Yük testi** | Gecikme ve verim | k6, özel üretici | `tools/load-test/` |
| **Kaos testi** | Servis/broker öldürülünce ne oluyor? | Elle + betik (ileride Chaos Mesh) | `tools/chaos/` |

**Altın senaryolar** (her sürümde çalıştırılan sabit testler):

1. **Temiz spektrum:** 10 dk, jammer yok → 0 jamming alarmı beklenir
2. **Tek dar bant jammer:** t=60 sn'de başlar → 10 sn içinde alarm
3. **Tarayan jammer:** Frekans tarayan jammer → tespit edilmeli
4. **Düşük SNR:** Sinyaller gürültüye yakın → raporlanan doğruluk
5. **Kapalı döngü:** Jammer → plan önerisi → onay → aktif plan

---

## 15. Güvenlik

- **Kimlik doğrulama:** Keycloak, OAuth2 / OpenID Connect; arayüz kullanıcı girişi, API Gateway JWT doğrulaması.
- **Yetkilendirme:** Rol bazlı (viewer / operator / admin), her servis kendi tarafında da rol kontrol eder (gateway'e körü körüne güvenmez).
- **Servisler arası:** Başlangıçta iç ağ; Faz 12'de 🔀 mTLS (karşılıklı TLS, yani iki tarafın da sertifikayla kimlik kanıtlaması) seçeneği değerlendirilir.
- **Gizli bilgiler:** `.env` (repoya girmez), K8s Secret; CI'da gizli bilgi taraması (gitleaks).
- **Bağımlılık güvenliği:** Dependabot veya Renovate ile güncellemeler; container imaj taraması (Trivy).
- **Girdi doğrulama:** Tüm dış girdiler (REST, konum akışı) şema ve aralık kontrolünden geçer.

---

## 16. Gözlemlenebilirlik (observability)

**Üç sütun:**

| Sütun | Nedir | Araç | Örnek |
|---|---|---|---|
| **Metrik** (metric) | Sayısal ölçümler | Prometheus + Grafana | `detector_inference_seconds`, `kafka_consumer_lag` |
| **Log** | Olay kayıtları (yapılandırılmış JSON) | Loki | `{"level":"warn","correlationId":"...","msg":"classifier timeout"}` |
| **İz** (trace) | Bir isteğin servisler arası yolculuğu | OpenTelemetry + Jaeger/Tempo | Jamming → plan akışının 6 servisten geçişi |

**Zorunlu metrikler (her servis):**
- İstek sayısı, hata sayısı, gecikme (RED metodu: Rate, Errors, Duration)
- Kafka tüketici gecikmesi (consumer lag, yani "okunmayı bekleyen mesaj sayısı")
- İş özelinde: tespit sayısı/sn, aktif jamming sayısı, saga süresi

**Korelasyon:** `correlationId` gelen istekten veya olay zarfından alınır, loglara ve izlere eklenir, sonraki olaylara aktarılır.

**Grafana panoları:**
1. Sistem sağlığı (tüm servislerin durumu)
2. Spektrum hattı (blok/sn, gecikme, tespit sayıları)
3. Planlama (saga başarı oranı, süreleri)
4. Kafka (topic başına gecikme)

---

## 17. Açık karar noktaları (çoktan seçmeli)

> Her karar verildiğinde ilgili satır **"Karar: X (ADR-NNN)"** olarak güncellenir.

### D-01: Mesaj altyapısı

| Seçenek | Artısı | Eksisi | Öğrenme değeri |
|---|---|---|---|
| **A. Apache Kafka (KRaft)** | Sektör standardı, olay saklama ve tekrar oynatma, CV'de çok değerli | Kurulumu ve kavramları ağır | Çok yüksek |
| B. RabbitMQ | Kolay, esnek yönlendirme | Olay saklama/tekrar oynatma zayıf | Orta |
| C. NATS JetStream | Hafif, hızlı | Sektörde Kafka kadar yaygın değil | Orta |
| D. Redpanda | Kafka uyumlu, tek binary, hafif | Lisans ve topluluk farkları | Yüksek (Kafka bilgisi aynen geçerli) |

**Karar: A — Apache Kafka (KRaft) (ADR-002).** Bilgisayar zorlanırsa yerelde D (Redpanda) ile değiştirilebilir (istemci kodu aynı kalır).

### D-02: Olay şema formatı ve registry

| Seçenek | Açıklama |
|---|---|
| **A. Protobuf + Apicurio Registry** | gRPC ile aynı dil, tek tip sözleşme; Apicurio açık kaynak |
| B. Protobuf + Confluent Schema Registry | Yaygın; lisansı "community" |
| C. Avro + Confluent | Kafka dünyasında klasik; ama gRPC için ayrıca Protobuf gerekir |
| D. JSON Schema | Okunabilir, kolay; büyük ve yavaş |
| Zarf: **E. Kendi zarfımız** / F. CloudEvents standardı | CloudEvents bir endüstri standardı, öğrenmeye değer |

**Karar: A + E — Protobuf + Apicurio Registry + Kendi Olay Zarfımız (ADR-003).** Faz 12'de F (CloudEvents) değerlendirilebilir.

### D-03: API Gateway

| Seçenek | Not |
|---|---|
| **A. Spring Cloud Gateway** | Java ekosistemiyle uyumlu, kodla yapılandırılır |
| B. Envoy | Yüksek performans, K8s dünyasında yaygın, YAML ile yapılandırma |
| C. Kong | Eklenti zengin |
| D. Traefik | K8s ile çok kolay |

**Karar: Go 1.23 Kenar API Gateway (`services/api-gateway`, JWT/RBAC + Redis rate limit + W3C `traceparent`) + Keycloak Realm + K8s Ingress (ADR-011).**

### D-04: Arayüz (c2-ui)

| Seçenek | Not |
|---|---|
| A. React + TypeScript + MapLibre | Web dünyasının standardı, harita kütüphaneleri çok |
| B. Flutter Web | Mevcut Flutter bilgisini kullanır; harita ve canvas performansı web'de değişken |
| C. Angular | Kurumsal ve savunma projelerinde yaygın |

**Önerim:** Karar Osman'ın. Yeni dil/çatı öğrenmek istiyorsan A; hızlı ilerlemek istiyorsan B.

### D-05: Radyo yayılım modeli

| Seçenek | Not |
|---|---|
| **A. Kademeli:** log-distance → arazi yükseklikli görüş hattı → Sionna RT | Her adımda çalışan sistem |
| B. Doğrudan Sionna RT | En gerçekçi; GPU ister, öğrenme eğrisi dik |
| C. ITM (Longley-Rice) modeli | Arazi tabanlı klasik model, GPU gerektirmez |

**Karar: A — Kademeli Fizik Modeli (FSPL + Log-Distance + DEM Knife-Edge + Jammer SINR) (ADR-009).** İleride aynı API sözleşmesinin arkasına Sionna RT veya ITM takılabilir.

### D-06: Ağ simülasyonu

| Seçenek | Not |
|---|---|
| A. ns-3 (C++) | Akademik standart, gerçekçi; C++ ve kurulum ağır |
| **B. Python + networkx ile basit model** (bağlantı grafı, sekme sayısı, tahmini gecikme) | Hızlı, anlaşılır |
| C. Önce B, sonra A | Kademeli |
| D. OMNeT++ | Alternatif simülatör |

**Karar: C — Önce Python + `networkx` (`netsim-svc`), ileride aynı HTTP sözleşmesiyle `ns-3` (ADR-010).**

### D-07: Nesne tespit modeli ve lisans

| Seçenek | Lisans | Not |
|---|---|---|
| A. Ultralytics YOLO (v8/11 ve sonrası) | AGPL-3.0 | En kolay kullanım; açık kaynak repoda sorun değil, ticari kullanımda kısıtlayıcı |
| B. YOLOX | Apache-2.0 | Ticari dostu, kurulumu biraz daha zahmetli |
| C. RT-DETR veya başka bir tespit modeli | Değişken | Karşılaştırma deneyi için |

**Karar: A — Ultralytics `yolo11n` (ADR-006).** Lisans (`AGPL-3.0`) README'de açıkça belirtilir; ONNX sayesinde ileride B/C ile kıyaslama yapılabilir.

### D-08: Model sunumu (serving)

| Seçenek | Not |
|---|---|
| **A. Servis içinde ONNX Runtime** | Basit, bağımlılık az |
| B. NVIDIA Triton Inference Server | Profesyonel, GPU paylaşımı; ağır |
| C. TorchServe | PyTorch'a özel |

**Karar: A — Servis içinde ONNX Runtime (ADR-007).** Faz 12'de B (Triton) değerlendirilebilir.

### D-09: Redis mi Valkey mi?

| Seçenek | Not |
|---|---|
| A. Redis | En bilinen; lisansı son yıllarda birkaç kez değişti |
| B. Valkey | Linux Foundation altında açık kaynak çatal, Redis ile uyumlu |

**Önerim:** Kod açısından fark yok. CV'de "Redis" yazmak için A; tamamen açık kaynak için B. Osman seçer.

### D-10: Zaman serisi veritabanı

| Seçenek | Not |
|---|---|
| **A. TimescaleDB** | PostgreSQL eklentisi, SQL aynı, PostGIS ile birlikte çalışır |
| B. InfluxDB | Zaman serisine özel, farklı sorgu dili |
| C. ClickHouse | Analitikte çok hızlı, ayrı bir sistem |

**Önerim:** A (öğrenilecek sistem sayısını azaltır).

### D-11: Yerelde veritabanı ayrımı

| Seçenek | Not |
|---|---|
| A. Her servis için ayrı PostgreSQL container'ı | En gerçekçi; RAM tüketir |
| **B. Tek PostgreSQL sunucusu, servis başına ayrı veritabanı + ayrı kullanıcı** | Hafif, kural yine korunur |
| C. Tek veritabanı, servis başına ayrı şema | En hafif; disiplin gerektirir |

**Karar: B — Tek PostgreSQL container + servis başına ayrı veritabanı ve ayrı kullanıcı (ADR-004).** Faz 12 Kubernetes'te A'ya geçilir.

### D-12: Outbox yayıncısı

| Seçenek | Not |
|---|---|
| **A. Servis içinde zamanlanmış görev** (her N ms'de outbox tablosunu oku, Kafka'ya bas) | Basit, anlaşılır |
| B. Debezium (CDC, Change Data Capture, yani "veritabanı değişikliklerini yakalama") | Profesyonel; ek altyapı |

**Önerim:** Önce A; Faz 12'de B ile değiştirip karşılaştır (güçlü bir öğrenme adımı).

### D-13: Sinyal işleme dili

| Seçenek | Not |
|---|---|
| **A. Önce Python, sonra Rust** | Ölçülebilir performans hikâyesi |
| B. Önce Python, sonra C++ | Savunma sanayiinde C++ çok yaygın |
| C. Doğrudan Rust | Daha hızlı ilerleme, daha sert öğrenme |

**Önerim:** A. Savunma sektörü hedefleniyorsa ileride B de denenebilir.

### D-14: Kimlik yönetimi

| Seçenek | Not |
|---|---|
| **A. Keycloak** | Tam özellikli, sektörde yaygın |
| B. Spring Authorization Server | Java içinde, daha çok kod |
| C. Faz 12'ye kadar kimlik yok | Başta hız kazandırır |

**Önerim:** C sonra A.

### D-15: Repo yapısı

| Seçenek | Not |
|---|---|
| **A. Monorepo** | Tek yerde her şey; sözleşmeler ortak; ajanın bağlamı tek repoda |
| B. Polyrepo (her servis ayrı repo) | Gerçek mikroservis ekiplerine daha yakın; yönetimi zor |

**Karar: A — Monorepo (ADR-001).**

### D-16: C# servislerinin kapsamı

| Seçenek | Not |
|---|---|
| **A. Sadece `alert-svc`** | Yeterli C# deneyimi |
| B. `alert-svc` + Blazor ile ayrı bir operasyon paneli | Daha fazla C# |
| C. `scenario-svc`'yi de C# ile yazmak | Java ve C#'ı karşılaştırma fırsatı |

**Önerim:** A; C# sevilirse B.

### D-17: Ajan kural dosyası

**Karar: B — Repo kökünde tek dosya `AGENTS.md` (ADR-005).** Bkz. [Bölüm 1](#1-bu-doküman-nedir-nasıl-kullanılır).

---

## 18. Etik ve kapsam sınırları

1. **Sadece açık ve sentetik veri.** Staj, kurum veya başka bir kaynaktan gelen gizli/kurum içi hiçbir veri, belge veya spesifikasyon bu repoya girmez.
2. **Gerçek RF yayını yok.** RTL-SDR gibi donanımlar eklenirse **sadece alıcı (dinleme)** olarak kullanılır. Hiçbir bileşen donanıma sinyal göndermez.
3. **Jamming sadece simülasyonda üretilir** ve sadece **tespit** amacıyla.
4. **Gerçek askeri protokoller, şifreleme algoritmaları, gerçek dalga biçimleri (waveform) ve gizli cihaz parametreleri uygulanmaz.** Telsiz profilleri kurgusaldır.
5. **Hedefleme, atış kontrolü, karıştırma/etkisizleştirme gibi zarar verici yetenekler kapsam dışıdır.**
6. **İnsan döngüde:** Sistem öneri yapar; plan insan onayı olmadan uygulanmaz.
7. **Çift kullanım anlatısı:** Proje "afet haberleşmesi ve taktik ağlarda haberleşme dayanıklılığı" olarak tanımlanır.
8. **İhracat kontrolü:** Savunmayla ilgili bazı teknolojiler ihracat kontrol rejimlerine tabidir. Kod genel amaçlı ve kamuya açık bilgiyle sınırlı tutulur; emin olunmayan durumda bir danışmana sorulur. (Bu bir hukuki görüş değildir.)

README'de bu bölümün kısa bir özeti yer alır.

---

## 19. Riskler

| Risk | Olasılık | Etki | Önlem |
|---|---|---|---|
| Kapsamın çok büyümesi, projenin bitmemesi | Yüksek | Yüksek | MVP-1 (Faz 6) tek başına tamamlanmış ürün; fazlar arası "bitti tanımı" |
| Yerel bilgisayarın tüm sistemi kaldıramaması | Orta | Orta | Redpanda, tek PostgreSQL (D-11), sadece çalışılan servisleri açmak |
| GPU erişimi | Orta | Orta | Bulut not defterleri; küçük modeller; CPU'da çıkarım |
| Sentetik veriyle eğitilen modelin gerçekte zayıf kalması | Yüksek | Düşük | Bunu ölçmek projenin bir bulgusu olur (domain shift analizi) |
| Ajanın anlaşılmayan kod üretmesi | Orta | Yüksek | Bölüm 2 kuralları; `[TODO-OSMAN]` çekirdek kısımlar; anlaşılmayan diff birleştirilmez |
| Yeni dillerin (Rust, Go, C#) öğrenme eğrisi | Yüksek | Orta | Her dil ayrı bir fazda, tek servisle tanıtılır |
| Ürün (Antigravity / Neon) değişiklikleri | Orta | Düşük | Doküman araçtan bağımsız; kural dosyası seçenekleri (D-17) |
| Lisans uyumsuzluğu | Düşük | Orta | D-07, D-09 kararları; README'de lisans tablosu |

---

## 20. Ekler

### Ek A — ADR şablonu

```markdown
# ADR-NNN: <Karar başlığı>

- **Tarih:** YYYY-AA-GG
- **Durum:** Önerildi | Kabul edildi | Değiştirildi (ADR-MMM ile)

## Bağlam
Hangi problem bu kararı gerektirdi? (2-5 cümle)

## Seçenekler
| Seçenek | Artısı | Eksisi |
|---|---|---|
| A | | |
| B | | |

## Karar
Hangi seçenek ve **neden**.

## Sonuçlar
- Olumlu:
- Olumsuz / ödünleşim (trade-off):
- Bu karar neyi zorlaştırır, ileride ne zaman tekrar değerlendirilmeli?
```

### Ek B — Servis README şablonu

```markdown
# <servis-adı>

**Dil:** ... | **Modül:** A/B | **Sahibi olduğu veri:** ...

## Ne yapar?
Tek cümle.

## Dinlediği olaylar
| Topic | Ne yapar |

## Yayınladığı olaylar
| Topic | Ne zaman |

## API
gRPC / REST uç noktaları

## Yerelde çalıştırma
...

## Önemli tasarım kararları
- ADR-xxx
```

### Ek C — Türkçe yorum örnekleri

**Java (outbox, transaction):**

```java
@Transactional
public Alert raiseAlert(JammingDetected event) {
    // [NEDEN] Alarm kaydı ve outbox kaydı AYNI transaction içinde yazılıyor.
    // Böylece "alarm yazıldı ama olay kayboldu" durumu imkânsız hale geliyor (dual-write problemi).
    Alert alert = alertRepository.save(Alert.from(event));
    outboxRepository.save(OutboxEntry.alertRaised(alert));
    return alert;
}
```

**Python (piksel → frekans dönüşümü):**

```python
def pixel_to_hz(x_px: float, image_width: int, f_start_hz: float, f_end_hz: float) -> float:
    # [FORMÜL] Spektrogramın yatay ekseni frekanstır; doğrusal ölçekte:
    # f = f_start + (x / genişlik) * (f_end - f_start)
    # [DİKKAT] dsp-svc frekans eksenini ters çevirirse (fftshift ayarı) bu formül de değişmeli.
    return f_start_hz + (x_px / image_width) * (f_end_hz - f_start_hz)
```

**Go (Kafka'ya toplu yazma):**

```go
// [NEDEN] Her konumu tek tek göndermek yerine 100 mesaj veya 50 ms dolunca toplu gönderiyoruz.
// Kafka'ya yapılan istek sayısı düşer, verim (throughput) artar.
// [DİKKAT] ctx iptal edilirse kalan mesajlar kaybolmasın diye önce flush ediyoruz.
```

**Rust (sahiplik):**

```rust
// [ÖĞREN] `block` burada "taşınıyor" (move). Bu satırdan sonra eski değişken kullanılamaz.
// Rust bu sayede aynı bellek bloğunun iki yerden değiştirilmesini derleme anında engeller.
let frame = compute_spectrogram(block, &config)?;
```

**C# (dedup):**

```csharp
// [NEDEN] SET NX EX: Anahtar yoksa yaz ve 60 sn sonra kendiliğinden silinsin.
// Anahtar zaten varsa aynı alarm 60 sn içinde ikinci kez üretilmez.
bool isNew = await _redis.StringSetAsync(dedupKey, "1", TimeSpan.FromSeconds(60), When.NotExists);
```

### Ek D — Ajana ilk görev için örnek komut (prompt)

```text
docs/PROJE.md dosyasını baştan sona oku ve Bölüm 2'deki kurallara uy.

Şu an Faz 0'dayız. Görevin:
1. Önce Faz 0'ın "yapılacaklar" listesini kendi cümlelerinle özetle ve 5-10 maddelik bir plan çıkar.
2. Kafka, Schema Registry, PostgreSQL (PostGIS + TimescaleDB), Redis, MinIO, Prometheus ve Grafana için
   docker-compose.yml yazmadan önce her birinin bu projede neden gerektiğini 2-3 cümleyle açıkla.
3. Bölüm 17'deki D-01, D-02, D-11 ve D-15 kararlarını bana Bölüm 2.3 formatında sor ve cevabımı bekle.
4. Kararlardan sonra ADR dosyalarını oluştur.
5. contracts/ klasörüne dokunma. Olay zarfını ve ilk .proto dosyasını birlikte, adım adım yazacağız.

Bitirdiğinde "Bu adımda öğrendiğin kavramlar" bölümünü ekle.
```

### Ek E — Kavram öğrenme sırası (kontrol listesi)

- [ ] Container nedir, image nedir? (Faz 0)
- [ ] Kafka: topic, partition, offset, consumer group (Faz 0-1)
- [ ] Protobuf ve gRPC; unary ve streaming çağrılar (Faz 0-1)
- [ ] ER modelleme: entity, ilişki, kardinalite, normalizasyon (Faz 0-2)
- [ ] Migration ve şema sürümleme (Faz 2)
- [ ] Idempotent tüketici (Faz 2)
- [ ] FFT ve spektrogram (Faz 3)
- [ ] Nesne tespiti: IoU, mAP, veri seti dengesi (Faz 4)
- [ ] Devre kesici, zaman aşımı, retry ve DLQ (Faz 5)
- [ ] Outbox pattern (Faz 6)
- [ ] WebSocket / SignalR (Faz 6)
- [ ] Rust sahiplik modeli (Faz 7)
- [ ] Go eşzamanlılık: goroutine, channel, context (Faz 8)
- [ ] PostGIS ve konumsal index (Faz 8)
- [ ] Cache-aside ve Redis veri yapıları (Faz 8)
- [ ] Optimizasyon: greedy, genetik algoritma (Faz 9)
- [ ] Saga pattern, dağıtık kilit (Faz 10)
- [ ] Pekiştirmeli öğrenme temelleri (Faz 11)
- [ ] Kubernetes temel nesneleri, Helm (Faz 12)
- [ ] Dağıtık izleme ve korelasyon (Faz 12)

---

*Bu doküman canlıdır. Her faz sonunda ve her ADR'den sonra güncellenir.*
