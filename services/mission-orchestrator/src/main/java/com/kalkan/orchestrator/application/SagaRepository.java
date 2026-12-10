package com.kalkan.orchestrator.application;

import com.kalkan.orchestrator.model.SagaDtos.SagaDto;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

/**
 * orchestrator_db Saga kalıcılık kapısı.
 */
public interface SagaRepository {

    void insertSaga(UUID sagaId, UUID scenarioId, String correlationId, String triggerType, String algorithm);

    void updateState(UUID sagaId, String state, UUID planId, String errorMessage, boolean finished);

    void appendStep(UUID sagaId, String stepName, String status, long durationMs, String detail);

    List<SagaDto> findRecentSagas(int limit);

    Optional<SagaDto> findSagaById(UUID sagaId);
}
