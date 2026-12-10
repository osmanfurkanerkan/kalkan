# ADR-010: Ağ Simülasyonu Motoru Seçimi (D-06)

- **Durum:** Kabul edildi (Faz 10 — 2026-12-10)
- **Karar Sahibi:** Osman Furkan Erkan
- **İlgili Bölüm:** `docs/KALKAN_PROJE.md` Bölüm 7.2.7 ve Bölüm 17 (D-06)

## Bağlam

`mission-orchestrator` tarafından önerilen yeni röle yerleşiminin yalnızca radyo görüş hattına değil, **uçtan uca ağ performansına** (bağlı birim oranı, çok-sekmeli gecikme `avg_latency_ms`, SINR kaynaklı paket kaybı `packet_loss_pct` ve genel KPI skoru) göre değerlendirilmesi gerekiyor. Bu servisin Saga akışı içinde milisaniye/saniye düzeyinde yanıt vermesi ve CPU-only CI/yerel ortamlarda hızlıca çalışması önemli.

## Seçenekler

1. **A. Doğrudan ns-3 (C++):** Gerçekçi paket/MAC simülasyonu, ancak ~2 GB+ imaj ve uzun C++ derleme süresi.
2. **B. Yalnızca Python + `networkx`:** Hızlı ve hafif çok-sekmeli graf ve trafik modeli.
3. **C. Kademeli — Önce Python + `networkx`, İleride `ns-3`** — *Seçildi*

## Karar

**Seçenek C** seçildi:
- Faz 10'da `services/netsim-svc/` (`:8008`) Python 3.12 + FastAPI + `networkx` ile kurulur.
- Röle-birim ve röle-röle omurga grafı üzerinde en kısa yol (Dijkstra / BFS sekme sayısı), SINR'ye bağlı bit/paket hata olasılığı (`PER`) ve röle yoğunluğu (kuyruk gecikmesi) modellenerek `connectedRatio`, `avgLatencyMs`, `packetLossPct`, `relayCount`, `score` KPI'ları döndürülür.
- Aynı `POST /api/netsim/simulate` HTTP sözleşmesi korunduğu için ileride `ns-3` motoru arka uca şeffaf biçimde takılabilir.

## Sonuçlar

- **Artıları:** < 50 MiB RAM, milisaniye düzeyinde simülasyon, %100 deterministik birim testleri, hızlı MVP-2 kapanışı.
- **Eksileri:** IEEE 802.11 / TDMA MAC katmanı çarpışma (contention) ayrıntılarını paket başlığı düzeyinde modellemez; bilinen sınır olarak raporlanır.
