package com.kalkan.scenario.application;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.google.protobuf.InvalidProtocolBufferException;
import com.google.protobuf.Timestamp;
import com.kalkan.scenario.api.dto.ScenarioDtos.CreatePlanRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.JammingZoneDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.RelaySiteDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.ScenarioDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.UnitPositionDto;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import kalkan.common.v1.Envelope.EventEnvelope;
import kalkan.ew.v1.Jamming.JammingCleared;
import kalkan.ew.v1.Jamming.JammingDetected;
import kalkan.planning.v1.Planning.PlanApproved;
import kalkan.telemetry.v1.Telemetry.UnitPositionReported;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Senaryo iş mantığı, Redis Cache-Aside, iyimser kilitleme (Optimistic Locking)
 * ve Kafka Protobuf olay işleme katmanı.
 */
@Service
public class ScenarioService {

    private static final Logger log = LoggerFactory.getLogger(ScenarioService.class);

    public static final UUID DEFAULT_SCENARIO_ID =
            UUID.fromString("10000000-0000-0000-0000-000000000001");
    private static final Duration CACHE_TTL = Duration.ofSeconds(60);
    private static final double DEFAULT_JAMMING_RADIUS_M = 2000.0;

    private static final Map<String, double[]> SENSOR_COORDS = Map.of(
            "S1", new double[] {39.9334, 32.8597},
            "S2", new double[] {39.9480, 32.8920},
            "S3", new double[] {39.9180, 32.8350});

    private final ScenarioRepository repository;
    private final StringRedisTemplate redis;
    private final ObjectMapper objectMapper;
    private final Counter cacheHits;
    private final Counter cacheMisses;
    private final Counter positionsIngested;
    private final Counter jammingZonesIngested;

    @Autowired
    public ScenarioService(
            ScenarioRepository repository,
            @Autowired(required = false) StringRedisTemplate redis,
            ObjectMapper objectMapper,
            MeterRegistry meterRegistry) {
        this.repository = repository;
        this.redis = redis;
        this.objectMapper = objectMapper;
        this.cacheHits = Counter.builder("kalkan_scenario_cache_hits_total")
                .description("Redis Cache-Aside isabet sayisi")
                .register(meterRegistry);
        this.cacheMisses = Counter.builder("kalkan_scenario_cache_misses_total")
                .description("Redis Cache-Aside iska sayisi")
                .register(meterRegistry);
        this.positionsIngested = Counter.builder("kalkan_scenario_positions_ingested_total")
                .description("Kafka units.positions.v1 uzerinden PostGIS'e yazilan konum sayisi")
                .register(meterRegistry);
        this.jammingZonesIngested = Counter.builder("kalkan_scenario_jamming_zones_total")
                .description("PostGIS jamming_zone tablosuna islenen karistirma bolgesi sayisi")
                .register(meterRegistry);
    }

    public List<ScenarioDto> listScenarios() {
        return repository.findAllScenarios();
    }

    /**
     * [ÖĞREN] Cache-Aside deseni: önce Redis'e bak (O(1) RAM). Yoksa Postgres'ten oku
     *         ve 60 saniye TTL ile Redis'e yaz. Redis geçici olarak kapalıysa DB'ye düşer.
     */
    public Optional<ScenarioDto> getScenario(UUID id) {
        String key = cacheKey(id);
        if (redis != null) {
            try {
                String cached = redis.opsForValue().get(key);
                if (cached != null) {
                    cacheHits.increment();
                    return Optional.of(objectMapper.readValue(cached, ScenarioDto.class));
                }
            } catch (Exception ex) {
                log.warn("Redis cache read failed for {}: {}", key, ex.getMessage());
            }
        }

        cacheMisses.increment();
        Optional<ScenarioDto> found = repository.findScenarioById(id);
        if (found.isPresent() && redis != null) {
            try {
                redis.opsForValue().set(key, objectMapper.writeValueAsString(found.get()), CACHE_TTL);
            } catch (Exception ex) {
                log.warn("Redis cache write failed for {}: {}", key, ex.getMessage());
            }
        }
        return found;
    }

    @Transactional
    public ScenarioDto createScenario(String name, String description, String createdBy) {
        return repository.createScenario(name, description, createdBy);
    }

    /**
     * [ÖĞREN] İyimser kilitleme (Optimistic Locking) + Cache Eviction (önbellek temizliği):
     *         Güncelleme başarısız olursa (version uyuşmazlığı) OptimisticLockConflictException fırlatılır.
     *         Başarılı olursa bayat veri okumamak için Redis anahtarı hemen silinir.
     */
    @Transactional
    public ScenarioDto updateScenario(UUID id, String description, String status, int expectedVersion) {
        boolean updated = repository.updateScenarioOptimistic(id, description, status, expectedVersion);
        if (!updated) {
            throw new OptimisticLockConflictException(id, expectedVersion);
        }
        evictCache(id);
        return repository.findScenarioById(id).orElseThrow();
    }

    public List<UnitPositionDto> listLatestUnits(UUID scenarioId) {
        return repository.findLatestUnits(scenarioId);
    }

    public List<UnitPositionDto> findUnitsInArea(UUID scenarioId, double lat, double lon, double radiusM) {
        if (lat < -90.0 || lat > 90.0 || lon < -180.0 || lon > 180.0) {
            throw new IllegalArgumentException("Coordinates out of WGS84 bounds");
        }
        if (radiusM <= 0 || radiusM > 200_000) {
            throw new IllegalArgumentException("radiusM must be between 1 and 200000 meters");
        }
        return repository.findUnitsInArea(scenarioId, lat, lon, radiusM);
    }

    public List<RelaySiteDto> listRelaySites(UUID scenarioId) {
        return repository.findRelayCandidateSites(scenarioId);
    }

    public List<JammingZoneDto> listActiveJammingZones(UUID scenarioId) {
        return repository.findActiveJammingZones(scenarioId);
    }

    @Transactional
    public PlanDto createProposedPlan(UUID scenarioId, CreatePlanRequest req) {
        return repository.createProposedPlan(scenarioId, req);
    }

    public List<PlanDto> listPlans(UUID scenarioId) {
        return repository.findPlansByScenario(scenarioId);
    }

    /**
     * [ÖĞREN] Operatör (human-in-the-loop) onay akışı: PlanApproved Protobuf zarfını
     *         üretip aynı veritabanı işleminde outbox tablosuna yazar.
     */
    @Transactional
    public Optional<PlanDto> approvePlan(UUID planId, String actor) {
        Optional<PlanDto> existing = repository.findPlanById(planId);
        if (existing.isEmpty()) {
            return Optional.empty();
        }
        String cleanActor = (actor == null || actor.isBlank()) ? "osman-operator" : actor;
        Instant now = Instant.now();
        Timestamp ts = Timestamp.newBuilder()
                .setSeconds(now.getEpochSecond())
                .setNanos(now.getNano())
                .build();
        PlanApproved approvedMsg = PlanApproved.newBuilder()
                .setPlanId(planId.toString())
                .setScenarioId(existing.get().scenarioId().toString())
                .setApprovedBy(cleanActor)
                .setApprovedAt(ts)
                .build();
        EventEnvelope env = EventEnvelope.newBuilder()
                .setEventId(UUID.randomUUID().toString())
                .setEventType("planning.plan.approved.v1")
                .setSchemaVersion(1)
                .setOccurredAt(ts)
                .setProducer("scenario-svc")
                .setCorrelationId(planId.toString())
                .setPayload(approvedMsg.toByteString())
                .build();
        return repository.approvePlan(planId, cleanActor, env.toByteArray());
    }

    @Transactional
    public Optional<PlanDto> rejectPlan(UUID planId, String actor) {
        String cleanActor = (actor == null || actor.isBlank()) ? "osman-operator" : actor;
        return repository.rejectPlan(planId, cleanActor);
    }

    /**
     * Kafka'dan gelen EventEnvelope baytlarını çözüp ilgili scenario_db tablolarına işler.
     */
    @Transactional
    public void processEnvelopeBytes(byte[] rawBytes) throws InvalidProtocolBufferException {
        EventEnvelope env = EventEnvelope.parseFrom(rawBytes);
        String eventType = env.getEventType();

        switch (eventType) {
            case "units.positions.v1" -> handleUnitPosition(UnitPositionReported.parseFrom(env.getPayload()));
            case "ew.jamming.detected.v1" -> handleJammingDetected(JammingDetected.parseFrom(env.getPayload()));
            case "ew.jamming.cleared.v1" -> handleJammingCleared(JammingCleared.parseFrom(env.getPayload()));
            default -> log.debug("Ignoring unrelated event_type={}", eventType);
        }
    }

    private void handleUnitPosition(UnitPositionReported msg) {
        UUID scenarioId = parseUuidOrDefault(msg.getScenarioId(), DEFAULT_SCENARIO_ID);
        UUID unitId = parseUuidOrDefault(msg.getUnitId(), UUID.nameUUIDFromBytes(msg.getCallsign().getBytes()));
        String unitType = normalizeUnitType(msg.getUnitType());
        boolean relayCapable = "relay".equals(unitType) || "command".equals(unitType);
        Instant recordedAt = toInstant(msg.getRecordedAt());

        repository.ensureUnitAndRadio(scenarioId, unitId, msg.getCallsign(), unitType, relayCapable);
        repository.insertUnitPosition(
                unitId, recordedAt, msg.getLat(), msg.getLon(), msg.getAltitudeM(), msg.getSpeedMps());
        positionsIngested.increment();
    }

    private void handleJammingDetected(JammingDetected msg) {
        UUID sourceEventId = parseUuidOrDefault(msg.getAnomalyId(), UUID.randomUUID());
        double[] coords = SENSOR_COORDS.getOrDefault(msg.getSensorId(), new double[] {39.9334, 32.8597});
        repository.upsertJammingZone(
                DEFAULT_SCENARIO_ID,
                sourceEventId,
                msg.getSensorId(),
                coords[0],
                coords[1],
                DEFAULT_JAMMING_RADIUS_M,
                msg.getFLowHz(),
                msg.getFHighHz(),
                msg.getScore(),
                toInstant(msg.getFirstSeen()));
        jammingZonesIngested.increment();
    }

    private void handleJammingCleared(JammingCleared msg) {
        UUID sourceEventId = parseUuidOrDefault(msg.getAnomalyId(), null);
        if (sourceEventId != null) {
            repository.clearJammingZone(sourceEventId, toInstant(msg.getClearedAt()));
        }
    }

    private void evictCache(UUID id) {
        if (redis == null) {
            return;
        }
        try {
            redis.delete(cacheKey(id));
        } catch (Exception ex) {
            log.warn("Redis cache evict failed for {}: {}", id, ex.getMessage());
        }
    }

    private static String cacheKey(UUID id) {
        return "scenario:meta:" + id;
    }

    private static UUID parseUuidOrDefault(String raw, UUID fallback) {
        if (raw == null || raw.isBlank()) {
            return fallback;
        }
        try {
            return UUID.fromString(raw);
        } catch (IllegalArgumentException ex) {
            return fallback;
        }
    }

    private static String normalizeUnitType(String raw) {
        if (raw == null) {
            return "vehicle";
        }
        return switch (raw.toLowerCase()) {
            case "infantry", "vehicle", "relay", "command" -> raw.toLowerCase();
            default -> "vehicle";
        };
    }

    private static Instant toInstant(Timestamp ts) {
        if (ts == null || (ts.getSeconds() == 0 && ts.getNanos() == 0)) {
            return Instant.now();
        }
        return Instant.ofEpochSecond(ts.getSeconds(), ts.getNanos());
    }
}
