package com.kalkan.orchestrator.application;

import java.util.UUID;

/**
 * Aynı senaryo için dağıtık Redis kilidi başka bir Saga tarafından tutuluyorsa fırlatılır (HTTP 409).
 */
public class SagaLockBusyException extends RuntimeException {
    private final UUID scenarioId;

    public SagaLockBusyException(UUID scenarioId) {
        super("Replan saga already running for scenario " + scenarioId);
        this.scenarioId = scenarioId;
    }

    public UUID getScenarioId() {
        return scenarioId;
    }
}
