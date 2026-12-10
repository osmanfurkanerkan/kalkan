# netsim-svc (Python 3.12 + NetworkX — Taktik Ağ Simülatörü)

KALKAN Modül B (`RÖLE-İKİZ`) için önerilen röle yerleşimini çok-sekmeli (multi-hop) graf üzerinde simüle edip KPI'ları (`connectedRatio`, `avgLatencyMs`, `packetLossPct`, `score`) hesaplar ([ADR-010](../../docs/adr/ADR-010-ag-simulasyonu-secimi.md)).

## Uç Noktalar (`:8008`)
- `GET /health`, `GET /metrics`
- `POST /api/netsim/simulate`
