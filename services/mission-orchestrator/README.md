# mission-orchestrator (Java 21 + Spring Boot 3.4 — Saga Orkestratörü)

KALKAN Modül B (`RÖLE-İKİZ`) yeniden planlama iş akışını **Orkestrasyon Saga** deseni ve **Redis dağıtık kilidi** (`SET NX EX`) ile yönetir (`:8086`).

## Saga Adımları
`STARTED → FETCHING_SCENARIO → PROPAGATING → OPTIMIZING → SIMULATING → PROPOSED` (veya hata/zaman aşımında `FAILED` + `planning.plan.failed.v1`).

## Uç Noktalar
- `POST /api/orchestrator/replan` — Manuel veya test amaçlı yeniden planlama Saga'sı başlatır
- `GET /api/orchestrator/sagas` — Son Saga kayıtları ve adım süreleri
- `GET /actuator/health`, `GET /actuator/prometheus`
