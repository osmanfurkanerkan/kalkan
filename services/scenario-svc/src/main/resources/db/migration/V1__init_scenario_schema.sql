-- ==============================================================================
-- KALKAN — scenario_db İlk Şema Migration'ı (V1 — Faz 8, Bölüm 9.4.2, ADR-008)
-- PostGIS (WGS84 SRID 4326) + TimescaleDB Hypertable + N-M UNIT_RADIO + İyimser Kilit
-- ==============================================================================

CREATE TABLE scenario (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('draft', 'active', 'archived')),
    created_by  TEXT NOT NULL DEFAULT 'system',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- [ÖĞREN] İyimser kilitleme (Optimistic Locking): aynı anda iki güncelleme çakışırsa
    --         WHERE id = ? AND version = ? 0 satır günceller -> HTTP 409 Conflict!
    version     INT NOT NULL DEFAULT 0
);

CREATE TABLE terrain_area (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id UUID NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    boundary    geometry(Polygon, 4326) NOT NULL,
    dem_source  TEXT NOT NULL DEFAULT 'synthetic-srtm'
);
CREATE INDEX idx_terrain_area_geo ON terrain_area USING GIST (boundary);

CREATE TABLE radio_profile (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name               TEXT NOT NULL UNIQUE,
    freq_min_mhz       DOUBLE PRECISION NOT NULL,
    freq_max_mhz       DOUBLE PRECISION NOT NULL,
    tx_power_dbm       DOUBLE PRECISION NOT NULL,
    antenna_gain_dbi   DOUBLE PRECISION NOT NULL DEFAULT 2.0,
    rx_sensitivity_dbm DOUBLE PRECISION NOT NULL,
    CHECK (freq_min_mhz < freq_max_mhz)
);

CREATE TABLE unit (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id      UUID NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    callsign         TEXT NOT NULL,
    unit_type        TEXT NOT NULL CHECK (unit_type IN ('infantry', 'vehicle', 'relay', 'command')),
    is_relay_capable BOOLEAN NOT NULL DEFAULT false,
    UNIQUE (scenario_id, callsign)
);

-- [ÖĞREN] N-M ara tablo: bir birim birden fazla telsiz profili taşıyabilir (birleşik PK tekrarı önler)
CREATE TABLE unit_radio (
    unit_id          UUID NOT NULL REFERENCES unit(id) ON DELETE CASCADE,
    radio_profile_id UUID NOT NULL REFERENCES radio_profile(id),
    role             TEXT NOT NULL DEFAULT 'primary' CHECK (role IN ('primary', 'backup')),
    PRIMARY KEY (unit_id, radio_profile_id)
);

CREATE TABLE unit_position (
    unit_id     UUID NOT NULL REFERENCES unit(id) ON DELETE CASCADE,
    recorded_at TIMESTAMPTZ NOT NULL,
    location    geometry(Point, 4326) NOT NULL,
    altitude_m  DOUBLE PRECISION NOT NULL DEFAULT 900.0,
    speed_mps   DOUBLE PRECISION NOT NULL DEFAULT 0.0
);
SELECT create_hypertable('unit_position', 'recorded_at');
CREATE INDEX idx_unit_position_unit_time ON unit_position (unit_id, recorded_at DESC);
CREATE INDEX idx_unit_position_geo ON unit_position USING GIST (location);

CREATE TABLE relay_candidate_site (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    terrain_area_id   UUID NOT NULL REFERENCES terrain_area(id) ON DELETE CASCADE,
    name              TEXT NOT NULL,
    location          geometry(Point, 4326) NOT NULL,
    elevation_m       DOUBLE PRECISION NOT NULL,
    max_mast_height_m DOUBLE PRECISION NOT NULL DEFAULT 15.0,
    accessible        BOOLEAN NOT NULL DEFAULT true
);
CREATE INDEX idx_relay_site_geo ON relay_candidate_site USING GIST (location);

CREATE TABLE jamming_zone (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id     UUID NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    source_event_id UUID NOT NULL UNIQUE,
    sensor_code     TEXT NOT NULL,
    area            geometry(Polygon, 4326) NOT NULL,
    f_low_hz        DOUBLE PRECISION NOT NULL,
    f_high_hz       DOUBLE PRECISION NOT NULL,
    severity        DOUBLE PRECISION NOT NULL,
    detected_at     TIMESTAMPTZ NOT NULL,
    cleared_at      TIMESTAMPTZ
);
CREATE INDEX idx_jamming_zone_geo ON jamming_zone USING GIST (area);

CREATE TABLE plan (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_id  UUID NOT NULL REFERENCES scenario(id) ON DELETE CASCADE,
    saga_id      UUID,
    trigger_type TEXT NOT NULL CHECK (trigger_type IN ('jamming', 'manual', 'scenario_change')),
    algorithm    TEXT NOT NULL CHECK (algorithm IN ('random', 'greedy', 'ga', 'ppo')),
    status       TEXT NOT NULL DEFAULT 'proposed'
                 CHECK (status IN ('proposed', 'approved', 'rejected', 'superseded')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    approved_by  TEXT
);

CREATE TABLE plan_relay_placement (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_id          UUID NOT NULL REFERENCES plan(id) ON DELETE CASCADE,
    unit_id          UUID REFERENCES unit(id),
    site_id          UUID NOT NULL REFERENCES relay_candidate_site(id),
    antenna_height_m DOUBLE PRECISION NOT NULL DEFAULT 10.0
);

-- [NEDEN] ADR-008: PLAN ile 1-1 ayrılmış KPI tablosu (plan oluştuğunda NULL sütun birikmez).
CREATE TABLE plan_kpi (
    plan_id         UUID PRIMARY KEY REFERENCES plan(id) ON DELETE CASCADE,
    connected_ratio DOUBLE PRECISION NOT NULL,
    avg_latency_ms  DOUBLE PRECISION NOT NULL,
    packet_loss_pct DOUBLE PRECISION NOT NULL,
    relay_count     INT NOT NULL,
    score           DOUBLE PRECISION NOT NULL
);

CREATE TABLE outbox (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    aggregate_type TEXT NOT NULL,
    aggregate_id   UUID NOT NULL,
    event_type     TEXT NOT NULL,
    payload        BYTEA NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at   TIMESTAMPTZ
);

-- ==============================================================================
-- Başlangıç Senaryosu (Ankara Taktik Test Alanı + 2 Telsiz Profili + 6 Röle Tepesi)
-- ==============================================================================
INSERT INTO scenario (id, name, description, status, created_by)
VALUES (
    '10000000-0000-0000-0000-000000000001',
    'ankara-tactical-demo',
    'KALKAN MVP-2 50 hareketli birim ve 6 aday röle tepesi Ankara senaryosu',
    'active',
    'system'
);

INSERT INTO terrain_area (id, scenario_id, name, boundary)
VALUES (
    '20000000-0000-0000-0000-000000000001',
    '10000000-0000-0000-0000-000000000001',
    'Ankara-Merkez-Sektor',
    ST_GeomFromText('POLYGON((32.78 39.87, 32.98 39.87, 32.98 40.01, 32.78 40.01, 32.78 39.87))', 4326)
);

INSERT INTO radio_profile (id, name, freq_min_mhz, freq_max_mhz, tx_power_dbm, antenna_gain_dbi, rx_sensitivity_dbm)
VALUES
    ('30000000-0000-0000-0000-000000000001', 'UHF-TACTICAL-433', 420.0, 450.0, 33.0, 3.0, -98.0),
    ('30000000-0000-0000-0000-000000000002', 'UHF-RELAY-HIGH',   420.0, 450.0, 40.0, 6.0, -104.0);

INSERT INTO relay_candidate_site (id, terrain_area_id, name, location, elevation_m, max_mast_height_m, accessible)
VALUES
    ('40000000-0000-0000-0000-000000000001', '20000000-0000-0000-0000-000000000001', 'Tepe-Kuzey-1', ST_SetSRID(ST_MakePoint(32.855, 39.985), 4326), 1180.0, 20.0, true),
    ('40000000-0000-0000-0000-000000000002', '20000000-0000-0000-0000-000000000001', 'Tepe-Dogu-2',  ST_SetSRID(ST_MakePoint(32.945, 39.955), 4326), 1240.0, 18.0, true),
    ('40000000-0000-0000-0000-000000000003', '20000000-0000-0000-0000-000000000001', 'Tepe-Guney-3', ST_SetSRID(ST_MakePoint(32.885, 39.885), 4326), 1150.0, 15.0, true),
    ('40000000-0000-0000-0000-000000000004', '20000000-0000-0000-0000-000000000001', 'Tepe-Bati-4',  ST_SetSRID(ST_MakePoint(32.805, 39.935), 4326), 1120.0, 15.0, true),
    ('40000000-0000-0000-0000-000000000005', '20000000-0000-0000-0000-000000000001', 'Tepe-Merkez-5',ST_SetSRID(ST_MakePoint(32.885, 39.940), 4326), 1060.0, 25.0, true),
    ('40000000-0000-0000-0000-000000000006', '20000000-0000-0000-0000-000000000001', 'Tepe-KD-6',    ST_SetSRID(ST_MakePoint(32.925, 39.980), 4326), 1290.0, 20.0, true);
