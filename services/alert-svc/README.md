# alert-svc (C# / .NET 8)

## Ne İş Yapar?
`ew.jamming.detected.v1` ve `ew.jamming.cleared.v1` Kafka olaylarını (Protobuf `EventEnvelope`) tüketir, `alert_db` içindeki kurallara (`alert_rule`) göre değerlendirir ve operatör alarmlarına çevirir:
- **Redis Tekrar Engelleme (Deduplication):** Aynı sensör ve bant için tekrar pencerelerinde (vars. 30 sn) alarm fırtınasını önler.
- **Durum Makinesi (`OPEN → ACKNOWLEDGED → RESOLVED`) & Denetim İzi (`alert_transition`):** Her durum değişikliği aktör ve not bilgisiyle kaydedilir; geçersiz geçişler reddedilir.
- **Transactional Outbox Pattern:** Yeni alarm kaydı ile `outbox` satırı **aynı PostgreSQL transaction'ında** yazılır; arka plan `OutboxPublisherWorker` bunu güvenilir şekilde Kafka `alerts.raised.v1` topic'ine yayınlar.
- **SignalR WebSocket (`/hubs/alerts`):** Yeni ve güncellenen alarmları `c2-ui` operatör ekranına saniyeler içinde anlık iter (**NFR-02 < 10 sn**).

## Uç Noktalar (`:8083`)
- `GET /api/alerts?status=open` — Alarmları ve geçiş geçmişini listeler
- `POST /api/alerts/{id}/ack` — Alarmı operatör onayına alır (`open → acknowledged`)
- `POST /api/alerts/{id}/resolve` — Alarmı kapatır (`open|acknowledged → resolved`)
- `GET /api/rules` — Aktif alarm kurallarını listeler
- `WS /hubs/alerts` — SignalR canlı alarm kanalı (`AlertRaised`, `AlertUpdated`)
- `GET /health`, `GET /ready`, `GET /metrics` — Gözlemlenebilirlik uçları

## Test
```bash
make test-alert
```
