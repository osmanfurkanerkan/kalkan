-- ==============================================================================
-- KALKAN — orchestrator_db İlk Şema Migration'ı (V1 — Faz 10 Saga Durum Makinesi)
-- ==============================================================================

CREATE TABLE saga_instance (
    id             UUID PRIMARY KEY,
    scenario_id    UUID NOT NULL,
    correlation_id TEXT NOT NULL,
    trigger_type   TEXT NOT NULL,
    algorithm      TEXT NOT NULL,
    state          TEXT NOT NULL
                   CHECK (state IN ('STARTED', 'FETCHING_SCENARIO', 'PROPAGATING', 'OPTIMIZING', 'SIMULATING', 'PROPOSED', 'FAILED')),
    plan_id        UUID,
    error_message  TEXT,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ
);
CREATE INDEX idx_saga_scenario_started ON saga_instance (scenario_id, started_at DESC);

CREATE TABLE saga_step_log (
    id          BIGSERIAL PRIMARY KEY,
    saga_id     UUID NOT NULL REFERENCES saga_instance(id) ON DELETE CASCADE,
    step_name   TEXT NOT NULL,
    status      TEXT NOT NULL CHECK (status IN ('OK', 'FAILED')),
    duration_ms BIGINT NOT NULL DEFAULT 0,
    detail      TEXT NOT NULL DEFAULT '',
    logged_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_saga_step_saga ON saga_step_log (saga_id, id ASC);
