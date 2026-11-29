package com.kalkan.spectrumquery.application;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.google.protobuf.Timestamp;
import com.kalkan.spectrumquery.api.dto.DetectionDto;
import com.kalkan.spectrumquery.api.dto.JammingEventDto;
import com.kalkan.spectrumquery.api.dto.SensorDto;
import com.kalkan.spectrumquery.infrastructure.KafkaSpectrumConsumer;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import kalkan.common.v1.Envelope.EventEnvelope;
import kalkan.ew.v1.Jamming.JammingCleared;
import kalkan.ew.v1.Jamming.JammingDetected;
import kalkan.spectrum.v1.Spectrum.DetectionLabel;
import kalkan.spectrum.v1.Spectrum.DetectionsPublished;
import kalkan.spectrum.v1.Spectrum.SpectrogramFrameReady;
import kalkan.spectrum.v1.Spectrum.SpectrumDetection;
import org.apache.kafka.clients.consumer.ConsumerRecord;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.kafka.support.Acknowledgment;

class SpectrumEventIngestionServiceTest {

    private InMemorySpectrumRepository repo;
    private SimpleMeterRegistry meterRegistry;
    private SpectrumEventIngestionService service;

    @BeforeEach
    void setUp() {
        repo = new InMemorySpectrumRepository();
        meterRegistry = new SimpleMeterRegistry();
        service = new SpectrumEventIngestionService(repo, meterRegistry);
    }

    @Test
    void duplicateDetectionEventIsIgnoredIdempotently() throws Exception {
        UUID eventId = UUID.randomUUID();
        UUID detId = UUID.randomUUID();
        UUID frameId = UUID.randomUUID();

        DetectionsPublished payload = DetectionsPublished.newBuilder()
                .setFrameId(frameId.toString())
                .setSensorId("S1")
                .setSessionId(UUID.randomUUID().toString())
                .setDetectorModelVersion("yolo11n-v1")
                .addDetections(SpectrumDetection.newBuilder()
                        .setDetectionId(detId.toString())
                        .setLabel(DetectionLabel.DETECTION_LABEL_SIGNAL)
                        .setTStart(protoNow())
                        .setTEnd(protoNow())
                        .setFLowHz(432_900_000.0)
                        .setFHighHz(433_000_000.0)
                        .setConfidence(0.92)
                        .setModulation("QPSK")
                        .setModulationConfidence(0.88)
                        .build())
                .build();

        byte[] rawEnvelope = EventEnvelope.newBuilder()
                .setEventId(eventId.toString())
                .setEventType("spectrum.detections.v1")
                .setSchemaVersion(1)
                .setOccurredAt(protoNow())
                .setProducer("detector-svc")
                .setCorrelationId(UUID.randomUUID().toString())
                .setPayload(payload.toByteString())
                .build()
                .toByteArray();

        // 1. geliş -> işlenmeli ve veritabanına 1 tespit + 1 sınıflandırma yazılmalı
        boolean firstResult = service.processEnvelopeBytes(rawEnvelope);
        // 2. geliş (aynı eventId) -> NFR-08 gereği tekrar kayıt oluşmamalı!
        boolean secondResult = service.processEnvelopeBytes(rawEnvelope);

        assertThat(firstResult).isTrue();
        assertThat(secondResult).isFalse();
        assertThat(repo.savedDetections).hasSize(1);
        assertThat(repo.savedClassifications).hasSize(1);
        assertThat(meterRegistry.get("kalkan_spectrum_query_events_processed_total").counter().count())
                .isEqualTo(1.0);
        assertThat(meterRegistry.get("kalkan_spectrum_query_events_duplicate_total").counter().count())
                .isEqualTo(1.0);
    }

    @Test
    void processesFrameReadyAndJammingLifecycleEvents() throws Exception {
        UUID frameId = UUID.randomUUID();
        SpectrogramFrameReady frameMsg = SpectrogramFrameReady.newBuilder()
                .setFrameId(frameId.toString())
                .setSensorId("S2")
                .setSessionId(UUID.randomUUID().toString())
                .setFrameStart(protoNow())
                .setDurationMs(262)
                .setFStartHz(433_375_000.0)
                .setFEndHz(433_625_000.0)
                .setFftSize(1024)
                .setBucket("kalkan-spectrograms")
                .setObjectKey("frames/S2/f1.png")
                .build();

        assertThat(service.processEnvelope(wrap("spectrum.frames.v1", frameMsg.toByteArray()))).isTrue();
        assertThat(repo.savedFrames).containsExactly(frameId);

        UUID anomalyId = UUID.randomUUID();
        JammingDetected jamMsg = JammingDetected.newBuilder()
                .setAnomalyId(anomalyId.toString())
                .setSensorId("S2")
                .setFLowHz(433_450_000.0)
                .setFHighHz(433_550_000.0)
                .setScore(0.95)
                .setExcessPowerDb(17.5)
                .setFirstSeen(protoNow())
                .addEvidenceDetectionIds(UUID.randomUUID().toString())
                .build();

        assertThat(service.processEnvelope(wrap("ew.jamming.detected.v1", jamMsg.toByteArray()))).isTrue();
        assertThat(repo.clearedAnomalies).isEmpty();

        JammingCleared clearMsg = JammingCleared.newBuilder()
                .setAnomalyId(anomalyId.toString())
                .setSensorId("S2")
                .setClearedAt(protoNow())
                .setDurationSec(12)
                .build();

        assertThat(service.processEnvelope(wrap("ew.jamming.cleared.v1", clearMsg.toByteArray()))).isTrue();
        assertThat(repo.clearedAnomalies).containsExactly(anomalyId);
    }

    @Test
    void rejectsMissingEventIdAndKafkaConsumerAcksPoisonPill() {
        EventEnvelope invalid = EventEnvelope.newBuilder()
                .setEventType("spectrum.detections.v1")
                .build();
        assertThatThrownBy(() -> service.processEnvelope(invalid))
                .isInstanceOf(IllegalArgumentException.class);

        KafkaSpectrumConsumer consumer = new KafkaSpectrumConsumer(service);
        AtomicInteger ackCount = new AtomicInteger(0);
        Acknowledgment ack = ackCount::incrementAndGet;

        // Bozuk Protobuf baytları tüketiciyi çökertmeden atlanmalı ve offset onaylanmalı
        ConsumerRecord<String, byte[]> poison =
                new ConsumerRecord<>("spectrum.detections.v1", 0, 42L, "S1", new byte[]{0x7f, 0x01, 0x02});
        consumer.onMessage(poison, ack);

        assertThat(ackCount.get()).isEqualTo(1);
    }

    private static EventEnvelope wrap(String eventType, byte[] payload) {
        return EventEnvelope.newBuilder()
                .setEventId(UUID.randomUUID().toString())
                .setEventType(eventType)
                .setSchemaVersion(1)
                .setOccurredAt(protoNow())
                .setProducer("test")
                .setCorrelationId(UUID.randomUUID().toString())
                .setPayload(com.google.protobuf.ByteString.copyFrom(payload))
                .build();
    }

    private static Timestamp protoNow() {
        Instant now = Instant.now();
        return Timestamp.newBuilder().setSeconds(now.getEpochSecond()).setNanos(now.getNano()).build();
    }

    /** Saf bellek içi sahte repository (birim testlerin hızı ve izolasyonu için). */
    private static final class InMemorySpectrumRepository implements SpectrumRepository {
        final Set<UUID> processed = new HashSet<>();
        final Map<String, UUID> sensors = new HashMap<>();
        final List<UUID> savedFrames = new ArrayList<>();
        final List<UUID> savedDetections = new ArrayList<>();
        final List<String> savedClassifications = new ArrayList<>();
        final List<UUID> clearedAnomalies = new ArrayList<>();

        @Override
        public boolean markEventProcessedIfNew(UUID eventId, String eventType, String correlationId) {
            return processed.add(eventId);
        }

        @Override
        public UUID ensureSensorExists(String sensorCode, double centerFreqHz, double sampleRateHz) {
            return sensors.computeIfAbsent(sensorCode, k -> UUID.randomUUID());
        }

        @Override
        public UUID ensureModelVersion(String task, String name, String version) {
            return UUID.nameUUIDFromBytes((task + ":" + name + ":" + version).getBytes());
        }

        @Override
        public void saveSpectrogramFrame(UUID frameId, UUID sensorId, UUID sessionId, Instant frameStart,
                int durationMs, double fStartHz, double fEndHz, int fftSize, String bucket, String objectKey) {
            savedFrames.add(frameId);
        }

        @Override
        public void saveDetection(UUID detectionId, UUID sensorId, UUID frameId, UUID modelVersionId,
                UUID sourceEventId, String label, Instant tStart, Instant tEnd, double fLowHz,
                double fHighHz, double confidence) {
            savedDetections.add(detectionId);
        }

        @Override
        public void saveClassification(UUID detectionId, UUID modelVersionId, String modulation, double confidence) {
            savedClassifications.add(modulation);
        }

        @Override
        public void saveJammingDetected(UUID anomalyId, UUID sensorId, UUID sourceEventId, double fLowHz,
                double fHighHz, double score, double excessPowerDb, Instant firstSeen,
                List<UUID> evidenceDetectionIds) {
            // kayıt edildi
        }

        @Override
        public void markJammingCleared(UUID anomalyId, Instant clearedAt) {
            clearedAnomalies.add(anomalyId);
        }

        @Override
        public List<SensorDto> findAllSensors() {
            return List.of();
        }

        @Override
        public List<DetectionDto> findDetections(String sensorCode, Instant from, Instant to, String label) {
            return List.of();
        }

        @Override
        public List<JammingEventDto> findJammingEvents(boolean activeOnly) {
            return List.of();
        }
    }
}
