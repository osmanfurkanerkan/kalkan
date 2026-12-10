package com.kalkan.orchestrator.application;

import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import com.kalkan.orchestrator.model.SagaDtos.OptimizationOutcome;
import com.kalkan.orchestrator.model.SagaDtos.ScenarioSnapshot;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Alt servislere (scenario-svc, propagation-svc, optimizer-svc, netsim-svc) giden
 * HTTP çağrılarını soyutlayan kapı (Port).
 */
public interface DownstreamGateway {

    ScenarioSnapshot fetchScenarioSnapshot(UUID scenarioId);

    Map<String, Object> computePropagationMatrix(ScenarioSnapshot snapshot);

    OptimizationOutcome optimizeRelays(Map<String, Object> matrix, String algorithm, int maxRelays);

    NetSimKpi simulateSelectedRelays(ScenarioSnapshot snapshot, List<String> selectedSiteIds);

    UUID saveProposedPlan(
            UUID scenarioId,
            UUID sagaId,
            String triggerType,
            String algorithm,
            List<String> selectedSiteIds,
            NetSimKpi kpi);
}
