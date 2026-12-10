package com.kalkan.orchestrator.application;

import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import java.util.List;
import java.util.UUID;

/**
 * Kafka'ya planning.plan.proposed.v1 ve planning.plan.failed.v1 Protobuf zarfları yayınlar.
 */
public interface PlanningEventPublisher {

    void publishPlanProposed(
            UUID planId,
            UUID sagaId,
            UUID scenarioId,
            String correlationId,
            String triggerType,
            String algorithm,
            List<String> selectedSiteIds,
            NetSimKpi kpi);

    void publishPlanFailed(
            UUID sagaId,
            UUID scenarioId,
            String correlationId,
            String failedStep,
            String reason);
}
