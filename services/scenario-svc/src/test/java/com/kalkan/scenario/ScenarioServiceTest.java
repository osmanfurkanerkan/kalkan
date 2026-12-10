package com.kalkan.scenario;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyDouble;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule;
import com.google.protobuf.Timestamp;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanKpiDto;
import com.kalkan.scenario.api.dto.ScenarioDtos.ScenarioDto;
import java.util.List;
import com.kalkan.scenario.application.OptimisticLockConflictException;
import com.kalkan.scenario.application.ScenarioRepository;
import com.kalkan.scenario.application.ScenarioService;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Instant;
import java.util.Optional;
import java.util.UUID;
import kalkan.common.v1.Envelope.EventEnvelope;
import kalkan.telemetry.v1.Telemetry.UnitPositionReported;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.ValueOperations;

class ScenarioServiceTest {

    private ScenarioRepository repo;
    private StringRedisTemplate redis;
    private ValueOperations<String, String> valueOps;
    private ObjectMapper mapper;
    private SimpleMeterRegistry meters;
    private ScenarioService service;

    @BeforeEach
    @SuppressWarnings("unchecked")
    void setUp() {
        repo = mock(ScenarioRepository.class);
        redis = mock(StringRedisTemplate.class);
        valueOps = mock(ValueOperations.class);
        when(redis.opsForValue()).thenReturn(valueOps);

        mapper = new ObjectMapper().registerModule(new JavaTimeModule());
        meters = new SimpleMeterRegistry();
        service = new ScenarioService(repo, redis, mapper, meters);
    }

    @Test
    void cacheAsideReadsDbOnceThenServesFromRedis() throws Exception {
        UUID id = ScenarioService.DEFAULT_SCENARIO_ID;
        ScenarioDto dto = new ScenarioDto(id, "ankara-demo", "desc", "active", "system", Instant.now(), 0);
        String serialized = mapper.writeValueAsString(dto);

        when(valueOps.get("scenario:meta:" + id)).thenReturn(null, serialized);
        when(repo.findScenarioById(id)).thenReturn(Optional.of(dto));

        Optional<ScenarioDto> first = service.getScenario(id);
        Optional<ScenarioDto> second = service.getScenario(id);

        assertTrue(first.isPresent());
        assertTrue(second.isPresent());
        assertEquals("ankara-demo", second.get().name());
        verify(repo, times(1)).findScenarioById(id);
        verify(valueOps, times(1)).set(eq("scenario:meta:" + id), anyString(), any());
        assertEquals(1.0, meters.counter("kalkan_scenario_cache_misses_total").count());
        assertEquals(1.0, meters.counter("kalkan_scenario_cache_hits_total").count());
    }

    @Test
    void optimisticLockEvictsCacheOnSuccessAndThrowsOnConflict() {
        UUID id = ScenarioService.DEFAULT_SCENARIO_ID;
        ScenarioDto v1 = new ScenarioDto(id, "ankara-demo", "updated", "active", "system", Instant.now(), 1);

        when(repo.updateScenarioOptimistic(id, "updated", "active", 0)).thenReturn(true);
        when(repo.findScenarioById(id)).thenReturn(Optional.of(v1));

        ScenarioDto updated = service.updateScenario(id, "updated", "active", 0);
        assertEquals(1, updated.version());
        verify(redis, times(1)).delete("scenario:meta:" + id);

        when(repo.updateScenarioOptimistic(id, "stale", "active", 0)).thenReturn(false);
        assertThrows(
                OptimisticLockConflictException.class,
                () -> service.updateScenario(id, "stale", "active", 0));
    }

    @Test
    void processesProtobufUnitPositionEnvelope() throws Exception {
        UUID unitId = UUID.randomUUID();
        UnitPositionReported payload = UnitPositionReported.newBuilder()
                .setScenarioId(ScenarioService.DEFAULT_SCENARIO_ID.toString())
                .setUnitId(unitId.toString())
                .setCallsign("RLY-01")
                .setUnitType("relay")
                .setLat(39.9412)
                .setLon(32.8615)
                .setAltitudeM(1120.0)
                .setSpeedMps(12.5)
                .setRecordedAt(Timestamp.newBuilder().setSeconds(Instant.now().getEpochSecond()).build())
                .build();

        EventEnvelope envelope = EventEnvelope.newBuilder()
                .setEventId(UUID.randomUUID().toString())
                .setEventType("units.positions.v1")
                .setSchemaVersion(1)
                .setProducer("telemetry-gateway")
                .setPayload(payload.toByteString())
                .build();

        service.processEnvelopeBytes(envelope.toByteArray());

        verify(repo, times(1))
                .ensureUnitAndRadio(ScenarioService.DEFAULT_SCENARIO_ID, unitId, "RLY-01", "relay", true);
        verify(repo, times(1))
                .insertUnitPosition(eq(unitId), any(Instant.class), eq(39.9412), eq(32.8615), eq(1120.0), eq(12.5));
        assertEquals(1.0, meters.counter("kalkan_scenario_positions_ingested_total").count());
    }

    @Test
    void rejectsInvalidSpatialQueryBounds() {
        UUID id = ScenarioService.DEFAULT_SCENARIO_ID;
        assertThrows(IllegalArgumentException.class, () -> service.findUnitsInArea(id, 95.0, 32.8, 1000.0));
        assertThrows(IllegalArgumentException.class, () -> service.findUnitsInArea(id, 39.9, 32.8, -50.0));
        verify(repo, times(0)).findUnitsInArea(any(), anyDouble(), anyDouble(), anyDouble());
    }

    @Test
    void approvePlanBuildsProtobufOutboxEnvelope() {
        UUID planId = UUID.randomUUID();
        UUID scenarioId = ScenarioService.DEFAULT_SCENARIO_ID;
        PlanKpiDto kpi = new PlanKpiDto(0.92, 18.5, 1.2, 3, 82.0);
        PlanDto proposed = new PlanDto(planId, scenarioId, UUID.randomUUID(), "jamming", "ga", "proposed", Instant.now(), null, List.of(), kpi);
        PlanDto approved = new PlanDto(planId, scenarioId, proposed.sagaId(), "jamming", "ga", "approved", Instant.now(), "osman", List.of(), kpi);

        when(repo.findPlanById(planId)).thenReturn(Optional.of(proposed));
        when(repo.approvePlan(eq(planId), eq("osman"), any(byte[].class))).thenReturn(Optional.of(approved));

        Optional<PlanDto> res = service.approvePlan(planId, "osman");
        assertTrue(res.isPresent());
        assertEquals("approved", res.get().status());
        assertEquals("osman", res.get().approvedBy());
        verify(repo, times(1)).approvePlan(eq(planId), eq("osman"), any(byte[].class));
    }
}
