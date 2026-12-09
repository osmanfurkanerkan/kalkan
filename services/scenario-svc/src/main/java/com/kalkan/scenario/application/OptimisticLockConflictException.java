package com.kalkan.scenario.application;

import java.util.UUID;

/**
 * [ÖĞREN] İyimser kilitleme (Optimistic Locking) çakışmasında fırlatılır;
 *         REST katmanı bunu HTTP 409 Conflict yanıtına çevirir.
 */
public class OptimisticLockConflictException extends RuntimeException {
    private final UUID scenarioId;
    private final int expectedVersion;

    public OptimisticLockConflictException(UUID scenarioId, int expectedVersion) {
        super("Scenario " + scenarioId + " version conflict (expectedVersion=" + expectedVersion + ")");
        this.scenarioId = scenarioId;
        this.expectedVersion = expectedVersion;
    }

    public UUID getScenarioId() {
        return scenarioId;
    }

    public int getExpectedVersion() {
        return expectedVersion;
    }
}
