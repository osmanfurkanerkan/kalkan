package com.kalkan.orchestrator.infrastructure;

import com.kalkan.orchestrator.application.SagaRepository;
import com.kalkan.orchestrator.model.SagaDtos.SagaDto;
import com.kalkan.orchestrator.model.SagaDtos.SagaStepDto;
import java.sql.Timestamp;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * orchestrator_db JDBC tabanlı Saga durum deposu.
 */
@Repository
public class JdbcSagaRepository implements SagaRepository {

    private final JdbcTemplate jdbc;

    public JdbcSagaRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public void insertSaga(
            UUID sagaId, UUID scenarioId, String correlationId, String triggerType, String algorithm) {
        jdbc.update(
                "INSERT INTO saga_instance (id, scenario_id, correlation_id, trigger_type, algorithm, state) "
                        + "VALUES (?, ?, ?, ?, ?, 'STARTED')",
                sagaId,
                scenarioId,
                correlationId,
                triggerType,
                algorithm);
    }

    @Override
    public void updateState(
            UUID sagaId, String state, UUID planId, String errorMessage, boolean finished) {
        if (finished) {
            jdbc.update(
                    "UPDATE saga_instance SET state = ?, plan_id = COALESCE(?, plan_id), "
                            + "error_message = ?, updated_at = now(), finished_at = now() WHERE id = ?",
                    state,
                    planId,
                    errorMessage,
                    sagaId);
        } else {
            jdbc.update(
                    "UPDATE saga_instance SET state = ?, updated_at = now() WHERE id = ?",
                    state,
                    sagaId);
        }
    }

    @Override
    public void appendStep(UUID sagaId, String stepName, String status, long durationMs, String detail) {
        jdbc.update(
                "INSERT INTO saga_step_log (saga_id, step_name, status, duration_ms, detail) "
                        + "VALUES (?, ?, ?, ?, ?)",
                sagaId,
                stepName,
                status,
                durationMs,
                detail == null ? "" : detail);
    }

    @Override
    public List<SagaDto> findRecentSagas(int limit) {
        List<UUID> ids = jdbc.query(
                "SELECT id FROM saga_instance ORDER BY started_at DESC LIMIT ?",
                (rs, rowNum) -> rs.getObject("id", UUID.class),
                limit);
        return ids.stream().map(this::findSagaById).flatMap(Optional::stream).toList();
    }

    @Override
    public Optional<SagaDto> findSagaById(UUID sagaId) {
        List<SagaDto> rows = jdbc.query(
                """
                SELECT id, scenario_id, correlation_id, trigger_type, algorithm,
                       state, plan_id, error_message, started_at, finished_at
                FROM saga_instance WHERE id = ?
                """,
                (rs, rowNum) -> {
                    Timestamp fin = rs.getTimestamp("finished_at");
                    return new SagaDto(
                            rs.getObject("id", UUID.class),
                            rs.getObject("scenario_id", UUID.class),
                            rs.getString("correlation_id"),
                            rs.getString("trigger_type"),
                            rs.getString("algorithm"),
                            rs.getString("state"),
                            rs.getObject("plan_id", UUID.class),
                            rs.getString("error_message"),
                            rs.getTimestamp("started_at").toInstant(),
                            fin == null ? null : fin.toInstant(),
                            findSteps(sagaId));
                },
                sagaId);
        return rows.stream().findFirst();
    }

    private List<SagaStepDto> findSteps(UUID sagaId) {
        return jdbc.query(
                "SELECT step_name, status, duration_ms, detail, logged_at "
                        + "FROM saga_step_log WHERE saga_id = ? ORDER BY id ASC",
                (rs, rowNum) -> new SagaStepDto(
                        rs.getString("step_name"),
                        rs.getString("status"),
                        rs.getLong("duration_ms"),
                        rs.getString("detail"),
                        rs.getTimestamp("logged_at").toInstant()),
                sagaId);
    }
}
