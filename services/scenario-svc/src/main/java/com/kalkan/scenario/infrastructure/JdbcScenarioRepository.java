package com.kalkan.scenario.infrastructure;

import com.kalkan.scenario.api.dto.ScenarioDtos.CreatePlanRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.JammingZoneDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanKpiDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanPlacementDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.RelaySiteDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.ScenarioDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.UnitPositionDto;
import com.kalkan.scenario.application.ScenarioRepository;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * PostGIS (SRID 4326) ve TimescaleDB tabanlı scenario_db JDBC deposu.
 * [NEDEN] JPA/Hibernate yerine çıplak JdbcTemplate kullanıyoruz; çünkü PostGIS
 *         ST_DWithin / ST_Buffer / geography dönüşümlerini doğrudan kontrol etmek
 *         hem sorgu planını öngörülebilir kılar hem bellek tüketimini düşük tutar.
 */
@Repository
public class JdbcScenarioRepository implements ScenarioRepository {

    private static final UUID DEFAULT_TACTICAL_RADIO_ID =
            UUID.fromString("30000000-0000-0000-0000-000000000001");
    private static final UUID DEFAULT_RELAY_RADIO_ID =
            UUID.fromString("30000000-0000-0000-0000-000000000002");

    private final JdbcTemplate jdbc;

    public JdbcScenarioRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public List<ScenarioDto> findAllScenarios() {
        return jdbc.query(
                "SELECT id, name, description, status, created_by, created_at, version "
                        + "FROM scenario ORDER BY created_at DESC",
                JdbcScenarioRepository::mapScenario);
    }

    @Override
    public Optional<ScenarioDto> findScenarioById(UUID id) {
        List<ScenarioDto> rows = jdbc.query(
                "SELECT id, name, description, status, created_by, created_at, version "
                        + "FROM scenario WHERE id = ?",
                JdbcScenarioRepository::mapScenario,
                id);
        return rows.stream().findFirst();
    }

    @Override
    public ScenarioDto createScenario(String name, String description, String createdBy) {
        UUID id = UUID.randomUUID();
        jdbc.update(
                "INSERT INTO scenario (id, name, description, status, created_by) "
                        + "VALUES (?, ?, ?, 'active', ?)",
                id,
                name,
                description == null ? "" : description,
                createdBy == null || createdBy.isBlank() ? "operator" : createdBy);
        return findScenarioById(id).orElseThrow();
    }

    @Override
    public boolean updateScenarioOptimistic(UUID id, String description, String status, int expectedVersion) {
        int updated = jdbc.update(
                "UPDATE scenario SET description = ?, status = ?, version = version + 1 "
                        + "WHERE id = ? AND version = ?",
                description,
                status,
                id,
                expectedVersion);
        return updated == 1;
    }

    @Override
    public void ensureUnitAndRadio(
            UUID scenarioId, UUID unitId, String callsign, String unitType, boolean relayCapable) {
        jdbc.update(
                "INSERT INTO unit (id, scenario_id, callsign, unit_type, is_relay_capable) "
                        + "VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO NOTHING",
                unitId,
                scenarioId,
                callsign,
                unitType,
                relayCapable);

        // [ÖĞREN] N-M ara tablo (unit_radio): her birime varsayılan taktik telsiz profili,
        //         röle yetenekli birimlere ek olarak yüksek güçlü röle telsizi bağlanır.
        jdbc.update(
                "INSERT INTO unit_radio (unit_id, radio_profile_id, role) "
                        + "VALUES (?, ?, 'primary') ON CONFLICT DO NOTHING",
                unitId,
                DEFAULT_TACTICAL_RADIO_ID);

        if (relayCapable) {
            jdbc.update(
                    "INSERT INTO unit_radio (unit_id, radio_profile_id, role) "
                            + "VALUES (?, ?, 'backup') ON CONFLICT DO NOTHING",
                    unitId,
                    DEFAULT_RELAY_RADIO_ID);
        }
    }

    @Override
    public void insertUnitPosition(
            UUID unitId, Instant recordedAt, double lat, double lon, double altM, double speedMps) {
        // [DİKKAT] PostGIS ST_MakePoint(lon, lat) sırasındadır: X = boylam (lon), Y = enlem (lat)!
        jdbc.update(
                "INSERT INTO unit_position (unit_id, recorded_at, location, altitude_m, speed_mps) "
                        + "VALUES (?, ?, ST_SetSRID(ST_MakePoint(?, ?), 4326), ?, ?)",
                unitId,
                Timestamp.from(recordedAt),
                lon,
                lat,
                altM,
                speedMps);
    }

    @Override
    public List<UnitPositionDto> findLatestUnits(UUID scenarioId) {
        String sql = """
                SELECT DISTINCT ON (u.id)
                       u.id AS unit_id,
                       u.scenario_id,
                       u.callsign,
                       u.unit_type,
                       u.is_relay_capable,
                       ST_Y(p.location) AS lat,
                       ST_X(p.location) AS lon,
                       p.altitude_m,
                       p.speed_mps,
                       p.recorded_at,
                       NULL::DOUBLE PRECISION AS distance_m
                FROM unit u
                JOIN unit_position p ON p.unit_id = u.id
                WHERE u.scenario_id = ?
                ORDER BY u.id, p.recorded_at DESC
                """;
        return jdbc.query(sql, JdbcScenarioRepository::mapUnitPosition, scenarioId);
    }

    @Override
    public List<UnitPositionDto> findUnitsInArea(UUID scenarioId, double lat, double lon, double radiusM) {
        // [ÖĞREN] PostGIS geography dönüşümü (::geography) WGS84 elipsoidi üzerinde
        //         gerçek metre cinsinden küresel mesafe hesaplar; derece hatası oluşmaz.
        String sql = """
                WITH latest AS (
                    SELECT DISTINCT ON (u.id)
                           u.id AS unit_id,
                           u.scenario_id,
                           u.callsign,
                           u.unit_type,
                           u.is_relay_capable,
                           p.location,
                           p.altitude_m,
                           p.speed_mps,
                           p.recorded_at
                    FROM unit u
                    JOIN unit_position p ON p.unit_id = u.id
                    WHERE u.scenario_id = ?
                    ORDER BY u.id, p.recorded_at DESC
                )
                SELECT unit_id,
                       scenario_id,
                       callsign,
                       unit_type,
                       is_relay_capable,
                       ST_Y(location) AS lat,
                       ST_X(location) AS lon,
                       altitude_m,
                       speed_mps,
                       recorded_at,
                       ST_Distance(location::geography, ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography) AS distance_m
                FROM latest
                WHERE ST_DWithin(location::geography, ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography, ?)
                ORDER BY distance_m ASC
                """;
        return jdbc.query(sql, JdbcScenarioRepository::mapUnitPosition, scenarioId, lon, lat, lon, lat, radiusM);
    }

    @Override
    public List<RelaySiteDto> findRelayCandidateSites(UUID scenarioId) {
        String sql = """
                SELECT s.id,
                       s.terrain_area_id,
                       s.name,
                       ST_Y(s.location) AS lat,
                       ST_X(s.location) AS lon,
                       s.elevation_m,
                       s.max_mast_height_m,
                       s.accessible
                FROM relay_candidate_site s
                JOIN terrain_area t ON t.id = s.terrain_area_id
                WHERE t.scenario_id = ?
                ORDER BY s.elevation_m DESC
                """;
        return jdbc.query(sql, (rs, rowNum) -> new RelaySiteDto(
                rs.getObject("id", UUID.class),
                rs.getObject("terrain_area_id", UUID.class),
                rs.getString("name"),
                rs.getDouble("lat"),
                rs.getDouble("lon"),
                rs.getDouble("elevation_m"),
                rs.getDouble("max_mast_height_m"),
                rs.getBoolean("accessible")),
                scenarioId);
    }

    @Override
    public void upsertJammingZone(
            UUID scenarioId,
            UUID sourceEventId,
            String sensorCode,
            double centerLat,
            double centerLon,
            double radiusM,
            double fLowHz,
            double fHighHz,
            double severity,
            Instant detectedAt) {
        // [NEDEN] ST_Buffer(...::geography, radiusM)::geometry ile sensör çevresinde gerçek
        //         metre yarıçaplı dairesel PostGIS Polygon oluşturuyoruz.
        String sql = """
                INSERT INTO jamming_zone
                    (scenario_id, source_event_id, sensor_code, area, f_low_hz, f_high_hz, severity, detected_at)
                VALUES
                    (?, ?, ?, ST_Buffer(ST_SetSRID(ST_MakePoint(?, ?), 4326)::geography, ?)::geometry, ?, ?, ?, ?)
                ON CONFLICT (source_event_id) DO NOTHING
                """;
        jdbc.update(
                sql,
                scenarioId,
                sourceEventId,
                sensorCode,
                centerLon,
                centerLat,
                radiusM,
                fLowHz,
                fHighHz,
                severity,
                Timestamp.from(detectedAt));
    }

    @Override
    public void clearJammingZone(UUID sourceEventId, Instant clearedAt) {
        jdbc.update(
                "UPDATE jamming_zone SET cleared_at = ? WHERE source_event_id = ? AND cleared_at IS NULL",
                Timestamp.from(clearedAt),
                sourceEventId);
    }

    @Override
    public List<JammingZoneDto> findActiveJammingZones(UUID scenarioId) {
        String sql = """
                SELECT id,
                       scenario_id,
                       source_event_id,
                       sensor_code,
                       ST_Y(ST_Centroid(area)) AS center_lat,
                       ST_X(ST_Centroid(area)) AS center_lon,
                       f_low_hz,
                       f_high_hz,
                       severity,
                       detected_at,
                       cleared_at
                FROM jamming_zone
                WHERE scenario_id = ? AND cleared_at IS NULL
                ORDER BY detected_at DESC
                """;
        return jdbc.query(sql, (rs, rowNum) -> {
            Timestamp cleared = rs.getTimestamp("cleared_at");
            return new JammingZoneDto(
                    rs.getObject("id", UUID.class),
                    rs.getObject("scenario_id", UUID.class),
                    rs.getObject("source_event_id", UUID.class),
                    rs.getString("sensor_code"),
                    rs.getDouble("center_lat"),
                    rs.getDouble("center_lon"),
                    rs.getDouble("f_low_hz"),
                    rs.getDouble("f_high_hz"),
                    rs.getDouble("severity"),
                    rs.getTimestamp("detected_at").toInstant(),
                    cleared == null ? null : cleared.toInstant());
        }, scenarioId);
    }

    @Override
    public PlanDto createProposedPlan(UUID scenarioId, CreatePlanRequest req) {
        UUID planId = UUID.randomUUID();
        String trigger = req.triggerType() == null || req.triggerType().isBlank() ? "jamming" : req.triggerType();
        String algo = req.algorithm() == null || req.algorithm().isBlank() ? "ga" : req.algorithm();

        jdbc.update(
                "INSERT INTO plan (id, scenario_id, saga_id, trigger_type, algorithm, status) "
                        + "VALUES (?, ?, ?, ?, ?, 'proposed')",
                planId,
                scenarioId,
                req.sagaId(),
                trigger,
                algo);

        if (req.selectedSiteIds() != null) {
            for (UUID siteId : req.selectedSiteIds()) {
                jdbc.update(
                        "INSERT INTO plan_relay_placement (plan_id, site_id, antenna_height_m) VALUES (?, ?, 15.0)",
                        planId,
                        siteId);
            }
        }

        jdbc.update(
                "INSERT INTO plan_kpi (plan_id, connected_ratio, avg_latency_ms, packet_loss_pct, relay_count, score) "
                        + "VALUES (?, ?, ?, ?, ?, ?)",
                planId,
                req.connectedRatio(),
                req.avgLatencyMs(),
                req.packetLossPct(),
                req.relayCount(),
                req.score());

        return findPlanById(planId).orElseThrow();
    }

    @Override
    public List<PlanDto> findPlansByScenario(UUID scenarioId) {
        List<UUID> ids = jdbc.query(
                "SELECT id FROM plan WHERE scenario_id = ? ORDER BY created_at DESC LIMIT 20",
                (rs, rowNum) -> rs.getObject("id", UUID.class),
                scenarioId);
        return ids.stream().map(this::findPlanById).flatMap(Optional::stream).toList();
    }

    @Override
    public Optional<PlanDto> findPlanById(UUID planId) {
        List<PlanDto> rows = jdbc.query(
                """
                SELECT p.id, p.scenario_id, p.saga_id, p.trigger_type, p.algorithm,
                       p.status, p.created_at, p.approved_by,
                       k.connected_ratio, k.avg_latency_ms, k.packet_loss_pct, k.relay_count, k.score
                FROM plan p
                LEFT JOIN plan_kpi k ON k.plan_id = p.id
                WHERE p.id = ?
                """,
                (rs, rowNum) -> {
                    PlanKpiDto kpi = rs.getObject("score") == null
                            ? null
                            : new PlanKpiDto(
                                    rs.getDouble("connected_ratio"),
                                    rs.getDouble("avg_latency_ms"),
                                    rs.getDouble("packet_loss_pct"),
                                    rs.getInt("relay_count"),
                                    rs.getDouble("score"));
                    return new PlanDto(
                            rs.getObject("id", UUID.class),
                            rs.getObject("scenario_id", UUID.class),
                            rs.getObject("saga_id", UUID.class),
                            rs.getString("trigger_type"),
                            rs.getString("algorithm"),
                            rs.getString("status"),
                            rs.getTimestamp("created_at").toInstant(),
                            rs.getString("approved_by"),
                            findPlacementsForPlan(planId),
                            kpi);
                },
                planId);
        return rows.stream().findFirst();
    }

    private List<PlanPlacementDto> findPlacementsForPlan(UUID planId) {
        return jdbc.query(
                """
                SELECT pr.site_id, s.name AS site_name, ST_Y(s.location) AS lat, ST_X(s.location) AS lon,
                       s.elevation_m, pr.antenna_height_m
                FROM plan_relay_placement pr
                JOIN relay_candidate_site s ON s.id = pr.site_id
                WHERE pr.plan_id = ?
                ORDER BY s.elevation_m DESC
                """,
                (rs, rowNum) -> new PlanPlacementDto(
                        rs.getObject("site_id", UUID.class),
                        rs.getString("site_name"),
                        rs.getDouble("lat"),
                        rs.getDouble("lon"),
                        rs.getDouble("elevation_m"),
                        rs.getDouble("antenna_height_m")),
                planId);
    }

    @Override
    public Optional<PlanDto> approvePlan(UUID planId, String actor, byte[] outboxPayload) {
        Optional<PlanDto> existing = findPlanById(planId);
        if (existing.isEmpty()) {
            return Optional.empty();
        }
        UUID scenarioId = existing.get().scenarioId();

        // [ÖĞREN] Human-in-the-loop onay: önce aynı senaryodaki eski onaylı plan 'superseded' olur,
        //         ardından yeni plan 'approved' olur ve aynı ACID işlemde outbox kaydı yazılır!
        jdbc.update(
                "UPDATE plan SET status = 'superseded' WHERE scenario_id = ? AND status = 'approved' AND id <> ?",
                scenarioId,
                planId);
        jdbc.update(
                "UPDATE plan SET status = 'approved', approved_by = ? WHERE id = ?",
                actor,
                planId);
        jdbc.update(
                "INSERT INTO outbox (aggregate_type, aggregate_id, event_type, payload, published_at) "
                        + "VALUES ('plan', ?, 'planning.plan.approved.v1', ?, now())",
                planId,
                outboxPayload);

        return findPlanById(planId);
    }

    @Override
    public Optional<PlanDto> rejectPlan(UUID planId, String actor) {
        int updated = jdbc.update(
                "UPDATE plan SET status = 'rejected', approved_by = ? WHERE id = ? AND status = 'proposed'",
                actor,
                planId);
        if (updated == 0) {
            return findPlanById(planId);
        }
        return findPlanById(planId);
    }

    private static ScenarioDto mapScenario(ResultSet rs, int rowNum) throws SQLException {
        return new ScenarioDto(
                rs.getObject("id", UUID.class),
                rs.getString("name"),
                rs.getString("description"),
                rs.getString("status"),
                rs.getString("created_by"),
                rs.getTimestamp("created_at").toInstant(),
                rs.getInt("version"));
    }

    private static UnitPositionDto mapUnitPosition(ResultSet rs, int rowNum) throws SQLException {
        double distRaw = rs.getDouble("distance_m");
        Double distanceM = rs.wasNull() ? null : distRaw;
        return new UnitPositionDto(
                rs.getObject("unit_id", UUID.class),
                rs.getObject("scenario_id", UUID.class),
                rs.getString("callsign"),
                rs.getString("unit_type"),
                rs.getBoolean("is_relay_capable"),
                rs.getDouble("lat"),
                rs.getDouble("lon"),
                rs.getDouble("altitude_m"),
                rs.getDouble("speed_mps"),
                rs.getTimestamp("recorded_at").toInstant(),
                distanceM);
    }
}
