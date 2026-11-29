package com.kalkan.spectrumquery.application;

import com.google.protobuf.InvalidProtocolBufferException;
import com.google.protobuf.Timestamp;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import kalkan.common.v1.Envelope.EventEnvelope;
import kalkan.ew.v1.Jamming.JammingCleared;
import kalkan.ew.v1.Jamming.JammingDetected;
import kalkan.spectrum.v1.Spectrum.DetectionLabel;
import kalkan.spectrum.v1.Spectrum.DetectionsPublished;
import kalkan.spectrum.v1.Spectrum.SpectrogramFrameReady;
import kalkan.spectrum.v1.Spectrum.SpectrumDetection;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Kafka'dan gelen Protobuf EventEnvelope mesajlarını çözer ve idempotent olarak
 * spectrum_db'ye yazar (Bölüm 7.1.7, NFR-08).
 */
@Service
public class SpectrumEventIngestionService {

    private static final Logger log = LoggerFactory.getLogger(SpectrumEventIngestionService.class);

    private final SpectrumRepository repository;
    private final Counter processedCounter;
    private final Counter duplicateCounter;

    public SpectrumEventIngestionService(SpectrumRepository repository, MeterRegistry meterRegistry) {
        this.repository = repository;
        this.processedCounter = Counter.builder("kalkan_spectrum_query_events_processed_total")
                .description("Veritabanina basariyla yazilan benzersiz olay sayisi")
                .register(meterRegistry);
        this.duplicateCounter = Counter.builder("kalkan_spectrum_query_events_duplicate_total")
                .description("Idempotency kontrolu ile atlanan tekrarli olay sayisi")
                .register(meterRegistry);
    }

    /**
     * [DİKKAT] @Transactional sınırı KRİTİKTİR:
     * `processed_event` kaydı ile asıl veri yazması (detection / anomaly_event) AYNI
     * veritabanı transaction'ında çalışır. Bir hata olursa ikisi birlikte geri alınır (rollback);
     * böylece olay hem kaydedilmemiş hem de "işlendi" sayılmış olmaz.
     *
     * @return true ise olay yeni işlendi, false ise tekrar (duplicate) olduğu için atlandı.
     */
    @Transactional
    public boolean processEnvelopeBytes(byte[] rawBytes) throws InvalidProtocolBufferException {
        EventEnvelope envelope = EventEnvelope.parseFrom(rawBytes);
        return processEnvelope(envelope);
    }

    @Transactional
    public boolean processEnvelope(EventEnvelope envelope) throws InvalidProtocolBufferException {
        UUID eventId = parseUuidOrFail(envelope.getEventId(), "event_id");
        String eventType = envelope.getEventType();
        String correlationId = envelope.getCorrelationId();

        boolean isNew = repository.markEventProcessedIfNew(eventId, eventType, correlationId);
        if (!isNew) {
            duplicateCounter.increment();
            log.info("Tekrarli olay atlandi (idempotent): eventId={} eventType={} correlationId={}",
                    eventId, eventType, correlationId);
            return false;
        }

        switch (eventType) {
            case "spectrum.frames.v1" -> handleFrameReady(SpectrogramFrameReady.parseFrom(envelope.getPayload()));
            case "spectrum.detections.v1" -> handleDetections(eventId, DetectionsPublished.parseFrom(envelope.getPayload()));
            case "ew.jamming.detected.v1" -> handleJammingDetected(eventId, JammingDetected.parseFrom(envelope.getPayload()));
            case "ew.jamming.cleared.v1" -> handleJammingCleared(JammingCleared.parseFrom(envelope.getPayload()));
            default -> log.warn("Bilinmeyen olay turu yoksayildi: eventId={} eventType={}", eventId, eventType);
        }

        processedCounter.increment();
        log.info("Olay basariyla islendi: eventId={} eventType={} correlationId={}",
                eventId, eventType, correlationId);
        return true;
    }

    private void handleFrameReady(SpectrogramFrameReady msg) {
        double centerFreq = (msg.getFStartHz() + msg.getFEndHz()) / 2.0;
        double bw = Math.max(1.0, msg.getFEndHz() - msg.getFStartHz());
        UUID sensorId = repository.ensureSensorExists(msg.getSensorId(), centerFreq, bw);
        UUID frameId = parseUuidOrDeterministic(msg.getFrameId());
        UUID sessionId = parseUuidOrDeterministic(msg.getSessionId());

        repository.saveSpectrogramFrame(
                frameId,
                sensorId,
                sessionId,
                toInstant(msg.getFrameStart()),
                msg.getDurationMs(),
                msg.getFStartHz(),
                msg.getFEndHz(),
                msg.getFftSize(),
                msg.getBucket().isBlank() ? "kalkan-spectrograms" : msg.getBucket(),
                msg.getObjectKey()
        );
    }

    private void handleDetections(UUID sourceEventId, DetectionsPublished msg) {
        UUID sensorId = repository.ensureSensorExists(msg.getSensorId(), 433_000_000.0, 250_000.0);
        UUID frameId = parseUuidOrDeterministic(msg.getFrameId());
        String modelVer = msg.getDetectorModelVersion().isBlank() ? "unknown" : msg.getDetectorModelVersion();
        UUID detectorModelId = repository.ensureModelVersion("detection", "yolo-spectrum", modelVer);

        for (SpectrumDetection det : msg.getDetectionsList()) {
            UUID detId = parseUuidOrDeterministic(det.getDetectionId());
            repository.saveDetection(
                    detId,
                    sensorId,
                    frameId,
                    detectorModelId,
                    sourceEventId,
                    mapLabel(det.getLabel()),
                    toInstant(det.getTStart()),
                    toInstant(det.getTEnd()),
                    det.getFLowHz(),
                    det.getFHighHz(),
                    det.getConfidence()
            );

            if (!det.getModulation().isBlank()) {
                UUID clsModelId = repository.ensureModelVersion("classification", "radioml-cnn", modelVer);
                repository.saveClassification(detId, clsModelId, det.getModulation(), det.getModulationConfidence());
            }
        }
    }

    private void handleJammingDetected(UUID sourceEventId, JammingDetected msg) {
        double center = (msg.getFLowHz() + msg.getFHighHz()) / 2.0;
        UUID sensorId = repository.ensureSensorExists(msg.getSensorId(), center, 250_000.0);
        UUID anomalyId = parseUuidOrDeterministic(msg.getAnomalyId());
        List<UUID> evidenceIds = msg.getEvidenceDetectionIdsList().stream()
                .map(SpectrumEventIngestionService::parseUuidOrDeterministic)
                .toList();

        repository.saveJammingDetected(
                anomalyId,
                sensorId,
                sourceEventId,
                msg.getFLowHz(),
                msg.getFHighHz(),
                msg.getScore(),
                msg.getExcessPowerDb(),
                toInstant(msg.getFirstSeen()),
                evidenceIds
        );
    }

    private void handleJammingCleared(JammingCleared msg) {
        UUID anomalyId = parseUuidOrDeterministic(msg.getAnomalyId());
        repository.markJammingCleared(anomalyId, toInstant(msg.getClearedAt()));
    }

    static String mapLabel(DetectionLabel label) {
        return switch (label) {
            case DETECTION_LABEL_SIGNAL -> "signal";
            case DETECTION_LABEL_WIDEBAND_NOISE -> "wideband_noise";
            case DETECTION_LABEL_SWEEP -> "sweep";
            case DETECTION_LABEL_BURST -> "burst";
            default -> "unspecified";
        };
    }

    private static Instant toInstant(Timestamp ts) {
        if (ts == null || (ts.getSeconds() == 0 && ts.getNanos() == 0)) {
            return Instant.now();
        }
        return Instant.ofEpochSecond(ts.getSeconds(), ts.getNanos());
    }

    private static UUID parseUuidOrFail(String value, String fieldName) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(fieldName + " bos olamaz");
        }
        return UUID.fromString(value);
    }

    private static UUID parseUuidOrDeterministic(String value) {
        if (value == null || value.isBlank()) {
            return UUID.randomUUID();
        }
        try {
            return UUID.fromString(value);
        } catch (IllegalArgumentException ex) {
            return UUID.nameUUIDFromBytes(value.getBytes());
        }
    }
}
