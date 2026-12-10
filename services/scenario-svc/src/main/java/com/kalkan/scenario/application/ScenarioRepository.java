package com.kalkan.scenario.application;

import com.kalkan.scenario.api.dto.ScenarioDtos.CreatePlanRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.JammingZoneDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.RelaySiteDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.ScenarioDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.UnitPositionDto;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * scenario_db (PostGIS + TimescaleDB) veri erişim soyutlaması.
 */
public interface ScenarioRepository {

    List<ScenarioDto> findAllScenarios();

    Optional<ScenarioDto> findScenarioById(UUID id);

    ScenarioDto createScenario(String name, String description, String createdBy);

    /**
     * [ÖĞREN] UPDATE scenario SET ..., version = version + 1 WHERE id = ? AND version = ?
     *         Güncellenen satır sayısı 1 ise true, çakışma varsa false döner.
     */
    boolean updateScenarioOptimistic(UUID id, String description, String status, int expectedVersion);

    void ensureUnitAndRadio(UUID scenarioId, UUID unitId, String callsign, String unitType, boolean relayCapable);

    void insertUnitPosition(UUID unitId, Instant recordedAt, double lat, double lon, double altM, double speedMps);

    List<UnitPositionDto> findLatestUnits(UUID scenarioId);

    List<UnitPositionDto> findUnitsInArea(UUID scenarioId, double lat, double lon, double radiusM);

    List<RelaySiteDto> findRelayCandidateSites(UUID scenarioId);

    void upsertJammingZone(
            UUID scenarioId,
            UUID sourceEventId,
            String sensorCode,
            double centerLat,
            double centerLon,
            double radiusM,
            double fLowHz,
            double fHighHz,
            double severity,
            Instant detectedAt);

    void clearJammingZone(UUID sourceEventId, Instant clearedAt);

    List<JammingZoneDto> findActiveJammingZones(UUID scenarioId);

    PlanDto createProposedPlan(UUID scenarioId, CreatePlanRequest req);

    List<PlanDto> findPlansByScenario(UUID scenarioId);

    Optional<PlanDto> findPlanById(UUID planId);

    Optional<PlanDto> approvePlan(UUID planId, String actor, byte[] outboxPayload);

    Optional<PlanDto> rejectPlan(UUID planId, String actor);
}
