package com.kalkan.orchestrator.model;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * mission-orchestrator Saga durum ve alt servis veri aktarım kayıtları.
 */
public final class SagaDtos {

    private SagaDtos() {}

    public record ReplanRequest(
            UUID scenarioId,
            String triggerType,
            String algorithm,
            Integer maxRelays) {}

    public record SagaStepDto(
            String stepName,
            String status,
            long durationMs,
            String detail,
            Instant loggedAt) {}

    public record SagaDto(
            UUID id,
            UUID scenarioId,
            String correlationId,
            String triggerType,
            String algorithm,
            String state,
            UUID planId,
            String errorMessage,
            Instant startedAt,
            Instant finishedAt,
            List<SagaStepDto> steps) {}

    public record ScenarioSnapshot(
            List<Map<String, Object>> units,
            List<Map<String, Object>> sites,
            List<Map<String, Object>> jammingZones) {}

    public record OptimizationOutcome(
            String algorithm,
            List<String> selectedSiteIds,
            double connectedRatio,
            double avgSinrDb,
            int relayCount,
            double score) {}

    public record NetSimKpi(
            double connectedRatio,
            double avgLatencyMs,
            double packetLossPct,
            int relayCount,
            double score) {}
}
