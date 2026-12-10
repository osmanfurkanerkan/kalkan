package com.kalkan.orchestrator.infrastructure;

import com.kalkan.orchestrator.application.ReplanSagaService;
import com.kalkan.orchestrator.application.SagaLockBusyException;
import kalkan.common.v1.Envelope.EventEnvelope;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.stereotype.Component;

/**
 * Modül A'dan gelen ew.jamming.detected.v1 olayını dinleyip Modül B yeniden planlama
 * Saga'sını otomatik tetikler (Kapalı Döngü: ALGILA -> KARAR VER -> YENİDEN YAPILANDIR).
 */
@Component
public class JammingSagaListener {

    private static final Logger log = LoggerFactory.getLogger(JammingSagaListener.class);

    private final ReplanSagaService sagaService;

    public JammingSagaListener(ReplanSagaService sagaService) {
        this.sagaService = sagaService;
    }

    @KafkaListener(topics = "ew.jamming.detected.v1", groupId = "${spring.kafka.consumer.group-id}")
    public void onJammingDetected(ConsumerRecord<String, byte[]> record, Acknowledgment ack) {
        try {
            EventEnvelope env = EventEnvelope.parseFrom(record.value());
            String corrId = env.getCorrelationId().isBlank() ? env.getEventId() : env.getCorrelationId();
            log.info("JammingDetected received (corrId={}); triggering automatic replan Saga", corrId);
            sagaService.executeReplan(
                    ReplanSagaService.DEFAULT_SCENARIO_ID,
                    "jamming",
                    "ga",
                    3,
                    corrId);
        } catch (SagaLockBusyException busy) {
            log.info("Skipping duplicate jamming trigger because lock is busy: {}", busy.getMessage());
        } catch (Exception ex) {
            log.error("Failed to process ew.jamming.detected.v1 record: {}", ex.getMessage());
        } finally {
            ack.acknowledge();
        }
    }
}
