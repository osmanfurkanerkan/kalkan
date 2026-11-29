-- ==============================================================================
-- KALKAN — spectrum-db İlk Şema Migration'ı (Bölüm 9.4.1, FR-A11, FR-A12)
-- [DİKKAT] Bu dosya bir kez uygulandıktan sonra ASLA düzenlenmez; yeni şema
--          değişiklikleri V2__...sql olarak eklenir.
-- ==============================================================================

-- PostGIS ve TimescaleDB eklentileri Faz 0 init-dbs.sh ile zaten aktiftir;
-- güvence olarak tekrar kontrol ediyoruz (sadece yetkili değilse hata vermez).
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS postgis;
    CREATE EXTENSION IF NOT EXISTS timescaledb;
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'Eklentiler zaten yonetici tarafindan aktif edildi.';
END $$;

-- 1. İdempotency (Tekrar Engelleme) tablosu
-- [NEDEN] Kafka "at-least-once" (en az bir kez) teslim yapar. Aynı event_id ikinci kez
--         geldiğinde INSERT ... ON CONFLICT DO NOTHING 0 satır döner ve olay yok sayılır.
CREATE TABLE processed_event (
    event_id      UUID PRIMARY KEY,
    event_type    TEXT NOT NULL,
    correlation_id TEXT,
    processed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Sensör Sahaları (3NF: aynı sahadaki birden fazla sensör konum tekrar etmesin)
CREATE TABLE sensor_site (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name          TEXT NOT NULL UNIQUE,
    location      geometry(Point, 4326) NOT NULL, -- [ÖĞREN] 4326 = WGS84 enlem/boylam
    elevation_m   DOUBLE PRECISION NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_sensor_site_geo ON sensor_site USING GIST (location);

-- Varsayılan saha kaydı (simüle edilen sensörlerin otomatik kaydı için)
INSERT INTO sensor_site (name, location, elevation_m)
VALUES ('default-sim-site', ST_SetSRID(ST_MakePoint(32.8597, 39.9334), 4326), 938.0)
ON CONFLICT (name) DO NOTHING;

-- 3. Sensörler
CREATE TABLE sensor (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id         UUID NOT NULL REFERENCES sensor_site(id),
    code            TEXT NOT NULL UNIQUE,         -- Ör: S1, S2, S3
    kind            TEXT NOT NULL DEFAULT 'simulated'
                    CHECK (kind IN ('simulated', 'rtl_sdr')),
    center_freq_hz  DOUBLE PRECISION NOT NULL DEFAULT 433000000.0,
    sample_rate_hz  DOUBLE PRECISION NOT NULL DEFAULT 250000.0,
    bandwidth_hz    DOUBLE PRECISION NOT NULL DEFAULT 250000.0,
    status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'inactive')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. Yakalama Oturumları
CREATE TABLE capture_session (
    id            UUID PRIMARY KEY,
    sensor_id     UUID NOT NULL REFERENCES sensor(id),
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at      TIMESTAMPTZ,
    scenario_file TEXT
);

-- 5. Model Sürümleri (FR-A11: hangi tespiti hangi model sürümü üretti?)
CREATE TABLE model_version (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task          TEXT NOT NULL CHECK (task IN ('detection', 'classification')),
    name          TEXT NOT NULL,
    version       TEXT NOT NULL,
    artifact_uri  TEXT NOT NULL DEFAULT '',
    metrics       JSONB NOT NULL DEFAULT '{}'::jsonb,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task, name, version)
);

-- 6. Spektrogram Kareleri (TimescaleDB Hypertable)
-- [DİKKAT] TimescaleDB kuralı: Hypertable üzerinde PRIMARY KEY mutlaka zaman sütununu
--          (`frame_start`) içermek zorundadır.
CREATE TABLE spectrogram_frame (
    id            UUID NOT NULL,
    sensor_id     UUID NOT NULL REFERENCES sensor(id),
    session_id    UUID NOT NULL,
    frame_start   TIMESTAMPTZ NOT NULL,
    duration_ms   INT NOT NULL CHECK (duration_ms > 0),
    f_start_hz    DOUBLE PRECISION NOT NULL,
    f_end_hz      DOUBLE PRECISION NOT NULL CHECK (f_end_hz > f_start_hz),
    fft_size      INT NOT NULL CHECK (fft_size > 0),
    bucket        TEXT NOT NULL DEFAULT 'kalkan-spectrograms',
    object_key    TEXT NOT NULL,
    PRIMARY KEY (id, frame_start)
);
SELECT create_hypertable('spectrogram_frame', 'frame_start', if_not_exists => TRUE);
CREATE INDEX idx_spectrogram_frame_sensor_time ON spectrogram_frame (sensor_id, frame_start DESC);

-- 7. Sinyal ve Jammer Tespitleri (TimescaleDB Hypertable)
CREATE TABLE detection (
    id                UUID NOT NULL,
    sensor_id         UUID NOT NULL REFERENCES sensor(id),
    frame_id          UUID NOT NULL,
    model_version_id  UUID NOT NULL REFERENCES model_version(id),
    source_event_id   UUID NOT NULL,
    label             TEXT NOT NULL
                      CHECK (label IN ('signal', 'wideband_noise', 'sweep', 'burst', 'unspecified')),
    t_start           TIMESTAMPTZ NOT NULL,
    t_end             TIMESTAMPTZ NOT NULL CHECK (t_end >= t_start),
    f_low_hz          DOUBLE PRECISION NOT NULL,
    f_high_hz         DOUBLE PRECISION NOT NULL CHECK (f_high_hz > f_low_hz),
    confidence        DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    PRIMARY KEY (id, t_start)
);
SELECT create_hypertable('detection', 't_start', if_not_exists => TRUE);
-- [NEDEN] En sık çalışacak sorgumuz: "Belirli bir sensörde, şu zaman aralığında ve etiketteki tespitler" (FR-A12)
CREATE INDEX idx_detection_sensor_time ON detection (sensor_id, t_start DESC);
CREATE INDEX idx_detection_sensor_label_time ON detection (sensor_id, label, t_start DESC);

-- 8. Modülasyon Sınıflandırması (1-1 ilişki örneği: detection_id UNIQUE)
CREATE TABLE classification (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    detection_id      UUID NOT NULL UNIQUE,
    model_version_id  UUID NOT NULL REFERENCES model_version(id),
    modulation        TEXT NOT NULL,
    confidence        DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0)
);

-- 9. Anomali / Jamming Şüphesi Olayları
CREATE TABLE anomaly_event (
    id              UUID PRIMARY KEY,
    sensor_id       UUID NOT NULL REFERENCES sensor(id),
    source_event_id UUID NOT NULL UNIQUE,
    kind            TEXT NOT NULL DEFAULT 'jamming_suspected',
    f_low_hz        DOUBLE PRECISION NOT NULL,
    f_high_hz       DOUBLE PRECISION NOT NULL CHECK (f_high_hz > f_low_hz),
    score           DOUBLE PRECISION NOT NULL CHECK (score >= 0.0 AND score <= 1.0),
    excess_power_db DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    first_seen      TIMESTAMPTZ NOT NULL,
    cleared_at      TIMESTAMPTZ
);
CREATE INDEX idx_anomaly_active ON anomaly_event (cleared_at) WHERE cleared_at IS NULL;
CREATE INDEX idx_anomaly_sensor_seen ON anomaly_event (sensor_id, first_seen DESC);

-- 10. Anomali Kanıtları (N-M ara tablo örneği, birleşik PK)
CREATE TABLE anomaly_evidence (
    anomaly_id    UUID NOT NULL REFERENCES anomaly_event(id) ON DELETE CASCADE,
    detection_id  UUID NOT NULL,
    PRIMARY KEY (anomaly_id, detection_id)
);
