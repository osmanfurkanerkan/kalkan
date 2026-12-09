package com.kalkan.scenario.infrastructure;

import com.kalkan.scenario.application.ScenarioService;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.stereotype.Component;

/**
 * Go telemetry-gateway'den gelen birim konumlarını (units.positions.v1) ve
 * Modül A karıştırma olaylarını (ew.jamming.*) tüketir.
 */
@Component
public class ScenarioKafkaConsumer {

    private static final Logger log = LoggerFactory.getLogger(ScenarioKafkaConsumer.class);

    private final ScenarioService service;

    public ScenarioKafkaConsumer(ScenarioService service) {
        this.service = service;
    }

    @KafkaListener(
            topics = {"units.positions.v1", "ew.jamming.detected.v1", "ew.jamming.cleared.v1"},
            groupId = "${spring.kafka.consumer.group-id}")
    public void onMessage(ConsumerRecord<String, byte[]> record, Acknowledgment ack) {
        try {
            service.processEnvelopeBytes(record.value());
            ack.acknowledge();
        } catch (Exception ex) {
            log.error(
                    "Kafka record processing failed (topic={}, offset={}): {}",
                    record.topic(),
                    record.offset(),
                    ex.getMessage());
            // [DİKKAT] Bozuk zarfın tüketiciyi sonsuz döngüde kilitlememesi için
            //          hatayı loglayıp offset'i ilerliyoruz (DLQ Faz 12'de eklenecek).
            ack.acknowledge();
        }
    }
}
