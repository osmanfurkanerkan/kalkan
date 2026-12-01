package com.kalkan.spectrumquery.application;

import com.kalkan.spectrumquery.api.dto.DetectionDto;
import com.kalkan.spectrumquery.api.dto.FrameDto;
import com.kalkan.spectrumquery.api.dto.JammingEventDto;
import com.kalkan.spectrumquery.api.dto.SensorDto;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * [ÖĞREN] Port arayüzü: Uygulama katmanı doğrudan JDBC/SQL detayına değil bu sözleşmeye
 * bağımlıdır; birim testlerde veritabanı olmadan davranış doğrulaması kolaylaşır.
 */
public interface SpectrumRepository {

    /**
     * Event kimliğini processed_event tablosuna eklemeyi dener.
     *
     * @return true ise olay YENİDİR ve işlenmelidir; false ise DAHA ÖNCE işlenmiştir (atla).
     */
    boolean markEventProcessedIfNew(UUID eventId, String eventType, String correlationId);

    UUID ensureSensorExists(String sensorCode, double centerFreqHz, double sampleRateHz);

    UUID ensureModelVersion(String task, String name, String version);

    void saveSpectrogramFrame(
            UUID frameId,
            UUID sensorId,
            UUID sessionId,
            Instant frameStart,
            int durationMs,
            double fStartHz,
            double fEndHz,
            int fftSize,
            String bucket,
            String objectKey
    );

    void saveDetection(
            UUID detectionId,
            UUID sensorId,
            UUID frameId,
            UUID modelVersionId,
            UUID sourceEventId,
            String label,
            Instant tStart,
            Instant tEnd,
            double fLowHz,
            double fHighHz,
            double confidence
    );

    void saveClassification(UUID detectionId, UUID modelVersionId, String modulation, double confidence);

    void saveJammingDetected(
            UUID anomalyId,
            UUID sensorId,
            UUID sourceEventId,
            double fLowHz,
            double fHighHz,
            double score,
            double excessPowerDb,
            Instant firstSeen,
            List<UUID> evidenceDetectionIds
    );

    void markJammingCleared(UUID anomalyId, Instant clearedAt);

    List<SensorDto> findAllSensors();

    List<DetectionDto> findDetections(String sensorCode, Instant from, Instant to, String label);

    List<JammingEventDto> findJammingEvents(boolean activeOnly);

    default List<FrameDto> findRecentFrames(String sensorCode, int limit) {
        return List.of();
    }
}
