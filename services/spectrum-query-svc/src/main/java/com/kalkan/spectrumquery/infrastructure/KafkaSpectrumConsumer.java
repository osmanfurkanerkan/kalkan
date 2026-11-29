package com.kalkan.spectrumquery.infrastructure;

import com.google.protobuf.InvalidProtocolBufferException;
import com.kalkan.spectrumquery.application.SpectrumEventIngestionService;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.Acknowledgment;
import org.springframework.stereotype.Component;

/**
 * Modül A spektrum ve jamming olaylarını Kafka'dan okur.
 */
@Component
@ConditionalOnProperty(name = "kalkan.kafka.enabled", havingValue = "true", matchIfMissing = true)
public class KafkaSpectrumConsumer {

    private static final Logger log = LoggerFactory.getLogger(KafkaSpectrumConsumer.class);

    private final SpectrumEventIngestionService ingestionService;

    public KafkaSpectrumConsumer(SpectrumEventIngestionService ingestionService) {
        this.ingestionService = ingestionService;
    }

    @KafkaListener(
            topics = {
                "${kalkan.kafka.topics.frames}",
                "${kalkan.kafka.topics.detections}",
                "${kalkan.kafka.topics.jamming-detected}",
                "${kalkan.kafka.topics.jamming-cleared}"
            },
            groupId = "${spring.kafka.consumer.group-id}"
    )
    public void onMessage(ConsumerRecord<String, byte[]> record, Acknowledgment ack) {
        try {
            ingestionService.processEnvelopeBytes(record.value());
            // [DİKKAT] Offset commit YALNIZCA veritabanı transaction'ı başarıyla tamamlandıktan
            //          sonra yapılır (at-least-once teslimat garantisi, Bölüm 8.5).
            ack.acknowledge();
        } catch (InvalidProtocolBufferException | IllegalArgumentException ex) {
            // [NEDEN] Kalıcı bozuk mesaj (poison pill) tüketiciyi sonsuz döngüde kilitlemesin diye
            //         loglayıp offset'i ilerletiyoruz (Faz 5'te <topic>.dlq'ya yönlendirilecek).
            log.error("Bozuk Protobuf mesaji atlandi: topic={} partition={} offset={}",
                    record.topic(), record.partition(), record.offset(), ex);
            ack.acknowledge();
        }
    }
}
