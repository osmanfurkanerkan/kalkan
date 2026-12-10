package com.kalkan.orchestrator.infrastructure;

import com.google.protobuf.Timestamp;
import com.kalkan.orchestrator.application.PlanningEventPublisher;
import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import kalkan.common.v1.Envelope.EventEnvelope;
import kalkan.planning.v1.Planning.PlanFailed;
import kalkan.planning.v1.Planning.PlanProposed;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

/**
 * planning.plan.proposed.v1 ve planning.plan.failed.v1 Protobuf olaylarını Kafka'ya basar.
 */
@Component
public class KafkaPlanningPublisher implements PlanningEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(KafkaPlanningPublisher.class);

    private final KafkaTemplate<String, byte[]> kafka;

    public KafkaPlanningPublisher(KafkaTemplate<String, byte[]> kafka) {
        this.kafka = kafka;
    }

    @Override
    public void publishPlanProposed(
            UUID planId,
            UUID sagaId,
            UUID scenarioId,
            String correlationId,
            String triggerType,
            String algorithm,
            List<String> selectedSiteIds,
            NetSimKpi kpi) {
        Timestamp ts = nowTs();
        PlanProposed payload = PlanProposed.newBuilder()
                .setPlanId(planId.toString())
                .setSagaId(sagaId.toString())
                .setScenarioId(scenarioId.toString())
                .setTriggerType(triggerType)
                .setAlgorithm(algorithm)
                .addAllSelectedSiteIds(selectedSiteIds)
                .setConnectedRatio(kpi.connectedRatio())
                .setAvgLatencyMs(kpi.avgLatencyMs())
                .setPacketLossPct(kpi.packetLossPct())
                .setRelayCount(kpi.relayCount())
                .setScore(kpi.score())
                .setProposedAt(ts)
                .build();

        sendEnvelope("planning.plan.proposed.v1", scenarioId.toString(), correlationId, ts, payload.toByteArray());
    }

    @Override
    public void publishPlanFailed(
            UUID sagaId,
            UUID scenarioId,
            String correlationId,
            String failedStep,
            String reason) {
        Timestamp ts = nowTs();
        PlanFailed payload = PlanFailed.newBuilder()
                .setSagaId(sagaId.toString())
                .setScenarioId(scenarioId.toString())
                .setFailedStep(failedStep)
                .setReason(reason)
                .setFailedAt(ts)
                .build();

        sendEnvelope("planning.plan.failed.v1", scenarioId.toString(), correlationId, ts, payload.toByteArray());
    }

    private void sendEnvelope(
            String topic, String key, String correlationId, Timestamp ts, byte[] payloadBytes) {
        try {
            EventEnvelope env = EventEnvelope.newBuilder()
                    .setEventId(UUID.randomUUID().toString())
                    .setEventType(topic)
                    .setSchemaVersion(1)
                    .setOccurredAt(ts)
                    .setProducer("mission-orchestrator")
                    .setCorrelationId(correlationId)
                    .setPayload(com.google.protobuf.ByteString.copyFrom(payloadBytes))
                    .build();
            kafka.send(topic, key, env.toByteArray());
        } catch (Exception ex) {
            log.warn("Kafka publish failed on topic {}: {}", topic, ex.getMessage());
        }
    }

    private static Timestamp nowTs() {
        Instant now = Instant.now();
        return Timestamp.newBuilder()
                .setSeconds(now.getEpochSecond())
                .setNanos(now.getNano())
                .build();
    }
}
