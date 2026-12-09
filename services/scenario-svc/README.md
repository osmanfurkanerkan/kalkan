# scenario-svc (Java 21 / Spring Boot 3 + PostGIS + TimescaleDB — Faz 8)

## Ne İş Yapar?
Modül B (RÖLE-İKİZ) ana kayıt defteridir (`:8085`, `scenario_db`):
- **Flyway + PostGIS + TimescaleDB:** `scenario` (iyimser kilitleme `version`), `terrain_area` (Polygon 4326), `radio_profile`, `unit`, `unit_radio` (N-M), `unit_position` (hypertable + GIST konumsal index), `relay_candidate_site`, `jamming_zone`, `plan`, `plan_relay_placement`, `plan_kpi` (ADR-008), `outbox`.
- **Kafka Tüketicisi:** Go `telemetry-gateway`'in `units.positions.v1` akışını ve `ew.jamming.detected/cleared.v1` olaylarını idempotent olarak `scenario_db`'ye işler.
- **PostGIS Konumsal Sorgu:** `GET /api/scenarios/{id}/units/in-area?lat=&lon=&radiusM=` (`ST_DWithin` geography metre hesabı) ile jamming dairesindeki birimleri döner.
- **Redis Cache-Aside:** Sık okunan senaryo özetlerini Redis'te önbellekler; güncellemede geçersiz kılar.

## Test
```bash
make test-scenario
```
