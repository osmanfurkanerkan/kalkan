package com.kalkan.orchestrator;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import com.kalkan.orchestrator.application.DistributedLockManager;
import com.kalkan.orchestrator.application.DownstreamGateway;
import com.kalkan.orchestrator.application.PlanningEventPublisher;
import com.kalkan.orchestrator.application.ReplanSagaService;
import com.kalkan.orchestrator.application.SagaLockBusyException;
import com.kalkan.orchestrator.application.SagaRepository;
import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import com.kalkan.orchestrator.model.SagaDtos.OptimizationOutcome;
import com.kalkan.orchestrator.model.SagaDtos.SagaDto;
import com.kalkan.orchestrator.model.SagaDtos.ScenarioSnapshot;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class ReplanSagaServiceTest {

    private SagaRepository repo;
    private DistributedLockManager locks;
    private DownstreamGateway gateway;
    private PlanningEventPublisher publisher;
    private SimpleMeterRegistry meters;
    private ReplanSagaService service;

    @BeforeEach
    void setUp() {
        repo = mock(SagaRepository.class);
        locks = mock(DistributedLockManager.class);
        gateway = mock(DownstreamGateway.class);
        publisher = mock(PlanningEventPublisher.class);
        meters = new SimpleMeterRegistry();
        service = new ReplanSagaService(repo, locks, gateway, publisher, meters);
    }

    @Test
    void happyPathSagaReachesProposedAndReleasesLock() {
        UUID scenarioId = ReplanSagaService.DEFAULT_SCENARIO_ID;
        UUID planId = UUID.randomUUID();
        String siteId = "40000000-0000-0000-0000-000000000001";

        when(locks.tryAcquire(eq("lock:replan:" + scenarioId), any(Duration.class)))
                .thenReturn(Optional.of("tok-1"));
        when(gateway.fetchScenarioSnapshot(scenarioId)).thenReturn(new ScenarioSnapshot(
                List.of(Map.of("unitId", "u1", "lat", 39.93, "lon", 32.86, "altitudeM", 900.0)),
                List.of(Map.of("id", siteId, "name", "Tepe-1", "lat", 39.98, "lon", 32.85, "elevationM", 1180.0)),
                List.of()));
        when(gateway.computePropagationMatrix(any())).thenReturn(Map.of("siteIds", List.of(siteId)));
        when(gateway.optimizeRelays(any(), eq("ga"), eq(3)))
                .thenReturn(new OptimizationOutcome("ga", List.of(siteId), 1.0, 22.0, 1, 95.0));
        when(gateway.simulateSelectedRelays(any(), eq(List.of(siteId))))
                .thenReturn(new NetSimKpi(1.0, 15.2, 0.3, 1, 94.1));
        when(gateway.saveProposedPlan(eq(scenarioId), any(), eq("jamming"), eq("ga"), eq(List.of(siteId)), any()))
                .thenReturn(planId);
        when(repo.findSagaById(any())).thenAnswer(inv -> Optional.of(new SagaDto(
                inv.getArgument(0), scenarioId, "corr-1", "jamming", "ga", "PROPOSED", planId, null,
                Instant.now(), Instant.now(), List.of())));

        SagaDto res = service.executeReplan(scenarioId, "jamming", "ga", 3, "corr-1");

        assertEquals("PROPOSED", res.state());
        assertEquals(planId, res.planId());
        verify(publisher, times(1))
                .publishPlanProposed(eq(planId), any(), eq(scenarioId), eq("corr-1"), eq("jamming"), eq("ga"), eq(List.of(siteId)), any());
        verify(locks, times(1)).release("lock:replan:" + scenarioId, "tok-1");
        assertEquals(1.0, meters.counter("kalkan_saga_completed_total", "outcome", "proposed").count());
    }

    @Test
    void rejectsConcurrentReplanWhenRedisLockIsBusy() {
        UUID scenarioId = ReplanSagaService.DEFAULT_SCENARIO_ID;
        when(locks.tryAcquire(eq("lock:replan:" + scenarioId), any(Duration.class)))
                .thenReturn(Optional.empty());

        assertThrows(
                SagaLockBusyException.class,
                () -> service.executeReplan(scenarioId, "jamming", "ga", 3, "corr-dup"));

        verify(gateway, never()).fetchScenarioSnapshot(any());
        verify(repo, never()).insertSaga(any(), any(), any(), any(), any());
        assertEquals(1.0, meters.counter("kalkan_saga_lock_rejected_total").count());
    }

    @Test
    void downstreamFailureMarksSagaFailedPublishesPlanFailedAndReleasesLock() {
        UUID scenarioId = ReplanSagaService.DEFAULT_SCENARIO_ID;
        String siteId = "40000000-0000-0000-0000-000000000001";

        when(locks.tryAcquire(eq("lock:replan:" + scenarioId), any(Duration.class)))
                .thenReturn(Optional.of("tok-fail"));
        when(gateway.fetchScenarioSnapshot(scenarioId)).thenReturn(new ScenarioSnapshot(
                List.of(Map.of("unitId", "u1", "lat", 39.93, "lon", 32.86, "altitudeM", 900.0)),
                List.of(Map.of("id", siteId, "name", "Tepe-1", "lat", 39.98, "lon", 32.85, "elevationM", 1180.0)),
                List.of()));
        when(gateway.computePropagationMatrix(any())).thenReturn(Map.of("siteIds", List.of(siteId)));
        when(gateway.optimizeRelays(any(), eq("ga"), anyInt()))
                .thenReturn(new OptimizationOutcome("ga", List.of(siteId), 1.0, 22.0, 1, 95.0));
        when(gateway.simulateSelectedRelays(any(), any()))
                .thenThrow(new RuntimeException("netsim-svc read timeout"));
        when(repo.findSagaById(any())).thenAnswer(inv -> Optional.of(new SagaDto(
                inv.getArgument(0), scenarioId, "corr-fail", "jamming", "ga", "FAILED", null,
                "SIMULATING: netsim-svc read timeout", Instant.now(), Instant.now(), List.of())));

        SagaDto res = service.executeReplan(scenarioId, "jamming", "ga", 3, "corr-fail");

        assertEquals("FAILED", res.state());
        assertNotNull(res.errorMessage());
        verify(publisher, times(1))
                .publishPlanFailed(any(), eq(scenarioId), eq("corr-fail"), eq("SIMULATING"), eq("netsim-svc read timeout"));
        verify(locks, times(1)).release("lock:replan:" + scenarioId, "tok-fail");
        verify(repo, times(1)).updateState(any(), eq("FAILED"), eq(null), anyString(), eq(true));
        verify(repo, times(1)).appendStep(any(), eq("SIMULATING"), eq("FAILED"), anyLong(), anyString());
    }
}
