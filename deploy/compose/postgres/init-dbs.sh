#!/bin/bash
# ==============================================================================
# KALKAN — PostgreSQL İlk Kurulum Betiği (ADR-004)
# [NEDEN] Tek PostgreSQL sunucusu içinde her servise KENDİ veritabanını ve
#         yalnızca kendi veritabanına yetkili KENDİ kullanıcısını oluşturur.
#         Böylece `database-per-service` sınırı veritabanı yetkisiyle zorlanır.
# ==============================================================================
set -euo pipefail

create_service_db() {
  local db_name="$1"
  local db_user="$2"
  local db_pass="$3"
  local enable_geo_ts="$4"

  echo "[KALKAN-INIT] Veritabani ve kullanici olusturuluyor: ${db_name} (${db_user})"

  psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname postgres <<-EOSQL
    DO \$\$
    BEGIN
      IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${db_user}') THEN
        CREATE ROLE ${db_user} LOGIN PASSWORD '${db_pass}';
      END IF;
    END
    \$\$;
    CREATE DATABASE ${db_name} OWNER ${db_user};
    -- [DİKKAT] PUBLIC erişimini kaldırarak başka servis kullanıcılarının bu DB'ye bağlanmasını engelliyoruz.
    REVOKE CONNECT ON DATABASE ${db_name} FROM PUBLIC;
    GRANT CONNECT ON DATABASE ${db_name} TO ${db_user};
EOSQL

  if [ "${enable_geo_ts}" = "true" ]; then
    echo "[KALKAN-INIT] PostGIS ve TimescaleDB eklentileri aktif ediliyor: ${db_name}"
    psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname "${db_name}" <<-EOSQL
      CREATE EXTENSION IF NOT EXISTS postgis;
      CREATE EXTENSION IF NOT EXISTS timescaledb;
EOSQL
  fi
}

# Modül A — spectrum-query-svc (PostGIS + TimescaleDB gerekli)
create_service_db "${SPECTRUM_DB_NAME}" "${SPECTRUM_DB_USER}" "${SPECTRUM_DB_PASS}" "true"

# Modül B — scenario-svc (PostGIS + TimescaleDB gerekli)
create_service_db "${SCENARIO_DB_NAME}" "${SCENARIO_DB_USER}" "${SCENARIO_DB_PASS}" "true"

# Modül A — alert-svc (yalnızca ilişkisel PostgreSQL)
create_service_db "${ALERT_DB_NAME}" "${ALERT_DB_USER}" "${ALERT_DB_PASS}" "false"

# Modül B — mission-orchestrator (yalnızca ilişkisel PostgreSQL)
create_service_db "${ORCHESTRATOR_DB_NAME}" "${ORCHESTRATOR_DB_USER}" "${ORCHESTRATOR_DB_PASS}" "false"

echo "[KALKAN-INIT] Tum servis veritabanlari basariyla hazirlandi."
