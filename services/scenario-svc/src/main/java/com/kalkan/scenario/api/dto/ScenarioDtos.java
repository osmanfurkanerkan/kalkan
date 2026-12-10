package com.kalkan.scenario.api.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * scenario-svc REST API ve Redis önbelleği için veri aktarım nesneleri (DTO).
 */
public final class ScenarioDtos {

    private ScenarioDtos() {}

    public record ScenarioDto(
            UUID id,
            String name,
            String description,
            String status,
            String createdBy,
            Instant createdAt,
            int version) {}

    public record CreateScenarioRequest(
            String name,
            String description,
            String createdBy) {}

    /**
     * [ÖĞREN] Optimistic Locking (İyimser Kilitleme): istemci okuduğu sürümü
     *         expectedVersion olarak geri gönderir. Arada başka biri güncelleme
     *         yaptıysa sunucu 409 Conflict döner ve sessiz veri ezilmesi engellenir.
     */
    public record UpdateScenarioRequest(
            String description,
            String status,
            int expectedVersion) {}

    public record UnitPositionDto(
            UUID unitId,
            UUID scenarioId,
            String callsign,
            String unitType,
            boolean relayCapable,
            double lat,
            double lon,
            double altitudeM,
            double speedMps,
            Instant recordedAt,
            Double distanceM) {}

    public record RelaySiteDto(
            UUID id,
            UUID terrainAreaId,
            String name,
            double lat,
            double lon,
            double elevationM,
            double maxMastHeightM,
            boolean accessible) {}

    public record JammingZoneDto(
            UUID id,
            UUID scenarioId,
            UUID sourceEventId,
            String sensorCode,
            double centerLat,
            double centerLon,
            double fLowHz,
            double fHighHz,
            double severity,
            Instant detectedAt,
            Instant clearedAt) {}

    public record CreatePlanRequest(
            UUID sagaId,
            String triggerType,
            String algorithm,
            List<UUID> selectedSiteIds,
            double connectedRatio,
            double avgLatencyMs,
            double packetLossPct,
            int relayCount,
            double score) {}

    public record PlanDecisionRequest(String actor) {}

    public record PlanPlacementDto(
            UUID siteId,
            String siteName,
            double lat,
            double lon,
            double elevationM,
            double antennaHeightM) {}

    public record PlanKpiDto(
            double connectedRatio,
            double avgLatencyMs,
            double packetLossPct,
            int relayCount,
            double score) {}

    public record PlanDto(
            UUID id,
            UUID scenarioId,
            UUID sagaId,
            String triggerType,
            String algorithm,
            String status,
            Instant createdAt,
            String approvedBy,
            List<PlanPlacementDto> placements,
            PlanKpiDto kpi) {}
}
