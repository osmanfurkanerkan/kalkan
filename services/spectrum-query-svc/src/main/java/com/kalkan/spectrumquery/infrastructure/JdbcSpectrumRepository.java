package com.kalkan.spectrumquery.infrastructure;

import com.kalkan.spectrumquery.api.dto.DetectionDto;
import com.kalkan.spectrumquery.api.dto.FrameDto;
import com.kalkan.spectrumquery.api.dto.JammingEventDto;
import com.kalkan.spectrumquery.api.dto.SensorDto;
import com.kalkan.spectrumquery.application.SpectrumRepository;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * [NEDEN] JPA/Hibernate yerine doğrudan Spring JdbcTemplate kullanıyoruz:
 * TimescaleDB hypertable bileşik anahtarları, PostGIS ST_X/ST_Y fonksiyonları ve
 * PostgreSQL `ON CONFLICT DO NOTHING` idempotency sorguları saf SQL ile çok daha
 * şeffaf, hızlı ve `EXPLAIN ANALYZE` ile denetlenebilir olur.
 */
@Repository
public class JdbcSpectrumRepository implements SpectrumRepository {

    private final JdbcTemplate jdbc;

    public JdbcSpectrumRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public boolean markEventProcessedIfNew(UUID eventId, String eventType, String correlationId) {
        // [ÖĞREN] PostgreSQL atomik idempotency kilidi:
        // Aynı event_id aynı anda iki kez gelse bile yalnızca biri 1 satır ekler, diğeri 0 döner.
        int inserted = jdbc.update(
                """
                INSERT INTO processed_event (event_id, event_type, correlation_id)
                VALUES (?, ?, ?)
                ON CONFLICT (event_id) DO NOTHING
                """,
                eventId,
                eventType,
                correlationId
        );
        return inserted == 1;
    }

    @Override
    public UUID ensureSensorExists(String sensorCode, double centerFreqHz, double sampleRateHz) {
        jdbc.update(
                """
                INSERT INTO sensor (site_id, code, kind, center_freq_hz, sample_rate_hz, bandwidth_hz, status)
                SELECT id, ?, 'simulated', ?, ?, ?, 'active'
                FROM sensor_site
                WHERE name = 'default-sim-site'
                ON CONFLICT (code) DO NOTHING
                """,
                sensorCode,
                centerFreqHz,
                sampleRateHz,
                sampleRateHz
        );
        return jdbc.queryForObject("SELECT id FROM sensor WHERE code = ?", UUID.class, sensorCode);
    }

    @Override
    public UUID ensureModelVersion(String task, String name, String version) {
        jdbc.update(
                """
                INSERT INTO model_version (task, name, version)
                VALUES (?, ?, ?)
                ON CONFLICT (task, name, version) DO NOTHING
                """,
                task,
                name,
                version
        );
        return jdbc.queryForObject(
                "SELECT id FROM model_version WHERE task = ? AND name = ? AND version = ?",
                UUID.class,
                task,
                name,
                version
        );
    }

    @Override
    public void saveSpectrogramFrame(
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
    ) {
        jdbc.update(
                """
                INSERT INTO spectrogram_frame
                    (id, sensor_id, session_id, frame_start, duration_ms, f_start_hz, f_end_hz, fft_size, bucket, object_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id, frame_start) DO NOTHING
                """,
                frameId,
                sensorId,
                sessionId,
                Timestamp.from(frameStart),
                durationMs,
                fStartHz,
                fEndHz,
                fftSize,
                bucket,
                objectKey
        );
    }

    @Override
    public void saveDetection(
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
    ) {
        jdbc.update(
                """
                INSERT INTO detection
                    (id, sensor_id, frame_id, model_version_id, source_event_id, label, t_start, t_end, f_low_hz, f_high_hz, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id, t_start) DO NOTHING
                """,
                detectionId,
                sensorId,
                frameId,
                modelVersionId,
                sourceEventId,
                label,
                Timestamp.from(tStart),
                Timestamp.from(tEnd),
                fLowHz,
                fHighHz,
                confidence
        );
    }

    @Override
    public void saveClassification(UUID detectionId, UUID modelVersionId, String modulation, double confidence) {
        jdbc.update(
                """
                INSERT INTO classification (detection_id, model_version_id, modulation, confidence)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (detection_id) DO NOTHING
                """,
                detectionId,
                modelVersionId,
                modulation,
                confidence
        );
    }

    @Override
    public void saveJammingDetected(
            UUID anomalyId,
            UUID sensorId,
            UUID sourceEventId,
            double fLowHz,
            double fHighHz,
            double score,
            double excessPowerDb,
            Instant firstSeen,
            List<UUID> evidenceDetectionIds
    ) {
        jdbc.update(
                """
                INSERT INTO anomaly_event
                    (id, sensor_id, source_event_id, kind, f_low_hz, f_high_hz, score, excess_power_db, first_seen)
                VALUES (?, ?, ?, 'jamming_suspected', ?, ?, ?, ?, ?)
                ON CONFLICT (source_event_id) DO NOTHING
                """,
                anomalyId,
                sensorId,
                sourceEventId,
                fLowHz,
                fHighHz,
                score,
                excessPowerDb,
                Timestamp.from(firstSeen)
        );
        for (UUID detId : evidenceDetectionIds) {
            jdbc.update(
                    """
                    INSERT INTO anomaly_evidence (anomaly_id, detection_id)
                    VALUES (?, ?)
                    ON CONFLICT (anomaly_id, detection_id) DO NOTHING
                    """,
                    anomalyId,
                    detId
            );
        }
    }

    @Override
    public void markJammingCleared(UUID anomalyId, Instant clearedAt) {
        jdbc.update(
                "UPDATE anomaly_event SET cleared_at = ? WHERE id = ? AND cleared_at IS NULL",
                Timestamp.from(clearedAt),
                anomalyId
        );
    }

    @Override
    public List<SensorDto> findAllSensors() {
        return jdbc.query(
                """
                SELECT s.id, s.code, s.kind, s.center_freq_hz, s.sample_rate_hz,
                       s.bandwidth_hz, s.status,
                       ST_Y(st.location) AS lat, ST_X(st.location) AS lon
                FROM sensor s
                JOIN sensor_site st ON st.id = s.site_id
                ORDER BY s.code ASC
                """,
                (rs, rowNum) -> new SensorDto(
                        rs.getObject("id", UUID.class),
                        rs.getString("code"),
                        rs.getString("kind"),
                        rs.getDouble("center_freq_hz"),
                        rs.getDouble("sample_rate_hz"),
                        rs.getDouble("bandwidth_hz"),
                        rs.getString("status"),
                        rs.getDouble("lat"),
                        rs.getDouble("lon")
                )
        );
    }

    @Override
    public List<DetectionDto> findDetections(String sensorCode, Instant from, Instant to, String label) {
        StringBuilder sql = new StringBuilder(
                """
                SELECT d.id, s.code AS sensor_code, d.frame_id, d.label,
                       d.t_start, d.t_end, d.f_low_hz, d.f_high_hz, d.confidence,
                       mv.version AS model_version,
                       c.modulation, c.confidence AS mod_confidence
                FROM detection d
                JOIN sensor s ON s.id = d.sensor_id
                JOIN model_version mv ON mv.id = d.model_version_id
                LEFT JOIN classification c ON c.detection_id = d.id
                WHERE s.code = ?
                """
        );
        List<Object> params = new ArrayList<>();
        params.add(sensorCode);

        if (from != null) {
            sql.append(" AND d.t_start >= ?");
            params.add(Timestamp.from(from));
        }
        if (to != null) {
            sql.append(" AND d.t_start <= ?");
            params.add(Timestamp.from(to));
        }
        if (label != null && !label.isBlank()) {
            sql.append(" AND d.label = ?");
            params.add(label);
        }
        sql.append(" ORDER BY d.t_start DESC LIMIT 500");

        return jdbc.query(
                sql.toString(),
                (rs, rowNum) -> {
                    double modConfVal = rs.getDouble("mod_confidence");
                    Double modConf = rs.wasNull() ? null : modConfVal;
                    return new DetectionDto(
                            rs.getObject("id", UUID.class),
                            rs.getString("sensor_code"),
                            rs.getObject("frame_id", UUID.class),
                            rs.getString("label"),
                            rs.getTimestamp("t_start").toInstant(),
                            rs.getTimestamp("t_end").toInstant(),
                            rs.getDouble("f_low_hz"),
                            rs.getDouble("f_high_hz"),
                            rs.getDouble("confidence"),
                            rs.getString("model_version"),
                            rs.getString("modulation"),
                            modConf
                    );
                },
                params.toArray()
        );
    }

    @Override
    public List<JammingEventDto> findJammingEvents(boolean activeOnly) {
        String sql = """
                SELECT a.id, s.code AS sensor_code, a.kind, a.f_low_hz, a.f_high_hz,
                       a.score, a.excess_power_db, a.first_seen, a.cleared_at
                FROM anomaly_event a
                JOIN sensor s ON s.id = a.sensor_id
                """
                + (activeOnly ? " WHERE a.cleared_at IS NULL" : "")
                + " ORDER BY a.first_seen DESC LIMIT 200";

        return jdbc.query(
                sql,
                (rs, rowNum) -> {
                    Timestamp clearedTs = rs.getTimestamp("cleared_at");
                    return new JammingEventDto(
                            rs.getObject("id", UUID.class),
                            rs.getString("sensor_code"),
                            rs.getString("kind"),
                            rs.getDouble("f_low_hz"),
                            rs.getDouble("f_high_hz"),
                            rs.getDouble("score"),
                            rs.getDouble("excess_power_db"),
                            rs.getTimestamp("first_seen").toInstant(),
                            clearedTs != null ? clearedTs.toInstant() : null
                    );
                }
        );
    }

    @Override
    public List<FrameDto> findRecentFrames(String sensorCode, int limit) {
        int safeLimit = Math.max(1, Math.min(limit, 50));
        return jdbc.query(
                """
                SELECT f.id, s.code AS sensor_code, f.frame_start, f.duration_ms,
                       f.f_start_hz, f.f_end_hz, f.bucket, f.object_key
                FROM spectrogram_frame f
                JOIN sensor s ON s.id = f.sensor_id
                WHERE s.code = ?
                ORDER BY f.frame_start DESC
                LIMIT ?
                """,
                (rs, rowNum) -> new FrameDto(
                        rs.getObject("id", UUID.class),
                        rs.getString("sensor_code"),
                        rs.getTimestamp("frame_start").toInstant(),
                        rs.getInt("duration_ms"),
                        rs.getDouble("f_start_hz"),
                        rs.getDouble("f_end_hz"),
                        rs.getString("bucket"),
                        rs.getString("object_key")
                ),
                sensorCode,
                safeLimit
        );
    }
}
