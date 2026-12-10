package com.kalkan.orchestrator.application;

import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import com.kalkan.orchestrator.model.SagaDtos.OptimizationOutcome;
import com.kalkan.orchestrator.model.SagaDtos.SagaDto;
import com.kalkan.orchestrator.model.SagaDtos.ScenarioSnapshot;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

/**
 * [ÖĞREN] Orkestrasyon Saga motoru:
 *         STARTED -> FETCHING_SCENARIO -> PROPAGATING -> OPTIMIZING -> SIMULATING -> PROPOSED
 *         Her adımın süresini orchestrator_db'ye yazar; herhangi bir alt servis zaman aşımına
 *         uğrarsa veya hata verirse Saga'yı FAILED durumuna çekip planning.plan.failed.v1 yayınlar
 *         ve finally bloğunda Redis dağıtık kilidini mutlaka serbest bırakır.
 */
@Service
public class ReplanSagaService {

    private static final Logger log = LoggerFactory.getLogger(ReplanSagaService.class);
    private static final Duration LOCK_TTL = Duration.ofSeconds(30);

    public static final UUID DEFAULT_SCENARIO_ID =
            UUID.fromString("10000000-0000-0000-0000-000000000001");

    private final SagaRepository repository;
    private final DistributedLockManager lockManager;
    private final DownstreamGateway gateway;
    private final PlanningEventPublisher publisher;
    private final Counter sagasSucceeded;
    private final Counter sagasFailed;
    private final Counter lockRejections;

    public ReplanSagaService(
            SagaRepository repository,
            DistributedLockManager lockManager,
            DownstreamGateway gateway,
            PlanningEventPublisher publisher,
            MeterRegistry meterRegistry) {
        this.repository = repository;
        this.lockManager = lockManager;
        this.gateway = gateway;
        this.publisher = publisher;
        this.sagasSucceeded = Counter.builder("kalkan_saga_completed_total")
                .tag("outcome", "proposed")
                .register(meterRegistry);
        this.sagasFailed = Counter.builder("kalkan_saga_completed_total")
                .tag("outcome", "failed")
                .register(meterRegistry);
        this.lockRejections = Counter.builder("kalkan_saga_lock_rejected_total")
                .register(meterRegistry);
    }

    public SagaDto executeReplan(
            UUID scenarioId,
            String triggerType,
            String algorithm,
            int maxRelays,
            String correlationId) {
        UUID targetScenario = scenarioId != null ? scenarioId : DEFAULT_SCENARIO_ID;
        String cleanTrigger = (triggerType == null || triggerType.isBlank()) ? "manual" : triggerType;
        String cleanAlgo = (algorithm == null || algorithm.isBlank()) ? "ga" : algorithm;
        int cleanMaxRelays = Math.max(1, Math.min(maxRelays, 6));
        String corrId = (correlationId == null || correlationId.isBlank())
                ? UUID.randomUUID().toString()
                : correlationId;

        String lockKey = "lock:replan:" + targetScenario;
        Optional<String> lockToken = lockManager.tryAcquire(lockKey, LOCK_TTL);
        if (lockToken.isEmpty()) {
            lockRejections.increment();
            throw new SagaLockBusyException(targetScenario);
        }

        UUID sagaId = UUID.randomUUID();
        repository.insertSaga(sagaId, targetScenario, corrId, cleanTrigger, cleanAlgo);
        String currentStep = "STARTED";

        try {
            // Adım 1: Senaryo birim, tepe ve aktif jammer anlık görüntüsü
            currentStep = "FETCHING_SCENARIO";
            repository.updateState(sagaId, currentStep, null, null, false);
            long t1 = System.currentTimeMillis();
            ScenarioSnapshot snapshot = gateway.fetchScenarioSnapshot(targetScenario);
            if (snapshot.units().isEmpty() || snapshot.sites().isEmpty()) {
                throw new IllegalStateException(
                        "Scenario snapshot has no units (" + snapshot.units().size()
                                + ") or no relay sites (" + snapshot.sites().size() + ")");
            }
            repository.appendStep(
                    sagaId,
                    currentStep,
                    "OK",
                    System.currentTimeMillis() - t1,
                    "units=" + snapshot.units().size() + ", sites=" + snapshot.sites().size()
                            + ", jammingZones=" + snapshot.jammingZones().size());

            // Adım 2: Radyo yayılım matrisi (propagation-svc)
            currentStep = "PROPAGATING";
            repository.updateState(sagaId, currentStep, null, null, false);
            long t2 = System.currentTimeMillis();
            Map<String, Object> matrix = gateway.computePropagationMatrix(snapshot);
            repository.appendStep(
                    sagaId,
                    currentStep,
                    "OK",
                    System.currentTimeMillis() - t2,
                    "SINR/kapsama matrisi hesaplandi");

            // Adım 3: Röle optimizasyonu (optimizer-svc)
            currentStep = "OPTIMIZING";
            repository.updateState(sagaId, currentStep, null, null, false);
            long t3 = System.currentTimeMillis();
            OptimizationOutcome opt = gateway.optimizeRelays(matrix, cleanAlgo, cleanMaxRelays);
            repository.appendStep(
                    sagaId,
                    currentStep,
                    "OK",
                    System.currentTimeMillis() - t3,
                    "algo=" + opt.algorithm() + ", relays=" + opt.relayCount()
                            + ", ratio=" + opt.connectedRatio());

            // Adım 4: Çok-sekmeli ağ simülasyonu (netsim-svc)
            currentStep = "SIMULATING";
            repository.updateState(sagaId, currentStep, null, null, false);
            long t4 = System.currentTimeMillis();
            NetSimKpi kpi = gateway.simulateSelectedRelays(snapshot, opt.selectedSiteIds());
            repository.appendStep(
                    sagaId,
                    currentStep,
                    "OK",
                    System.currentTimeMillis() - t4,
                    String.format(
                            "connected=%.1f%%, latency=%.2fms, loss=%.2f%%, score=%.2f",
                            kpi.connectedRatio() * 100.0,
                            kpi.avgLatencyMs(),
                            kpi.packetLossPct(),
                            kpi.score()));

            // Adım 5: Planı scenario_db'ye 'proposed' olarak kaydet + Kafka PlanProposed yayınla
            currentStep = "PROPOSED";
            long t5 = System.currentTimeMillis();
            UUID planId = gateway.saveProposedPlan(
                    targetScenario, sagaId, cleanTrigger, opt.algorithm(), opt.selectedSiteIds(), kpi);
            repository.updateState(sagaId, "PROPOSED", planId, null, true);
            repository.appendStep(
                    sagaId,
                    currentStep,
                    "OK",
                    System.currentTimeMillis() - t5,
                    "planId=" + planId);

            publisher.publishPlanProposed(
                    planId, sagaId, targetScenario, corrId, cleanTrigger, opt.algorithm(), opt.selectedSiteIds(), kpi);
            sagasSucceeded.increment();
            log.info("Saga {} PROPOSED plan {} for scenario {}", sagaId, planId, targetScenario);

            return repository.findSagaById(sagaId).orElseThrow();
        } catch (Exception ex) {
            String reason = ex.getMessage() != null ? ex.getMessage() : ex.getClass().getSimpleName();
            log.error("Saga {} FAILED at step {}: {}", sagaId, currentStep, reason);
            repository.appendStep(sagaId, currentStep, "FAILED", 0L, reason);
            repository.updateState(sagaId, "FAILED", null, currentStep + ": " + reason, true);
            publisher.publishPlanFailed(sagaId, targetScenario, corrId, currentStep, reason);
            sagasFailed.increment();
            return repository.findSagaById(sagaId).orElseThrow();
        } finally {
            // [DİKKAT] Saga başarılı da olsa başarısız da olsa Redis kilidi kesinlikle bırakılır!
            lockManager.release(lockKey, lockToken.get());
        }
    }

    public List<SagaDto> listRecentSagas(int limit) {
        return repository.findRecentSagas(Math.max(1, Math.min(limit, 50)));
    }

    public Optional<SagaDto> getSaga(UUID sagaId) {
        return repository.findSagaById(sagaId);
    }
}
