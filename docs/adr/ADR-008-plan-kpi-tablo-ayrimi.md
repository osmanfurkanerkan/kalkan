# ADR-008: `PLAN` ve `PLAN_KPI` Tablolarının 1-1 Ayrılması

- **Durum:** Kabul Edildi (2026-12-09)
- **Bağlam:** `scenario_db` şemasında (Bölüm 9.4.2) bir yeniden yapılandırma planı (`plan`) önce öneri (`proposed`) olarak oluşturulur; bu planın ağ simülasyonu sonuçları (`connected_ratio`, `avg_latency_ms`, `packet_loss_pct`, `relay_count`, `score`) daha sonra `netsim-svc` tarafından hesaplanır.
- **Seçenekler:**
  1. **`plan_kpi` ayrı 1-1 tablo (Seçilen):** PK'sı aynı zamanda `plan(id)` FK'sı olan ayrı bir tablo.
  2. KPI sütunlarını doğrudan `plan` tablosunun içine koymak.
- **Karar:** **Seçenek 1 (`plan_kpi` ayrı 1-1 tablo)** seçildi.
- **Gerekçe:**
  - Plan önerildiği anda KPI değerleri henüz mevcut değildir; ayrı tablo sayesinde `plan` tablosunda boş (`NULL`) sütunlar birikmez ve şema temiz (3NF) kalır.
  - Farklı optimizasyon veya simülasyon metrikleri eklendiğinde yalnızca `plan_kpi` tablosu genişler; `plan` satırlarının iyimser kilit/durum güncellemeleri KPI yazmalarıyla çakışmaz.
- **Ödünleşim (Trade-off):** Plan + KPI birlikte okunurken tek bir `LEFT JOIN plan_kpi` gerekir; ancak `plan_id` PK olduğu için index üzerinden milisaniye altı maliyetle çözülür.
