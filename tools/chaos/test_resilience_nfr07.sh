#!/usr/bin/env bash
# ==============================================================================
# KALKAN — Faz 12 Kaos / Dayanıklılık Testi (NFR-07: Servis Ölünce Sıfır Veri Kaybı)
# Senaryo:
#   1) Başlangıçtaki scenario_db.unit_position satır sayısını ölç.
#   2) Go telemetry-gateway'e 10 birimlik konum paketi #1 gönder.
#   3) Java scenario-svc konteynerini BİLEREK ÖLDÜR (docker kill)!
#   4) scenario-svc ÖLÜYKEN 20 birimlik konum paketi #2 gönder (Kafka tamponlar!).
#   5) scenario-svc'yi yeniden başlat ve Kafka'daki tüm mesajların eksiksiz
#      işlenip (+30 satır, 0 kayıp!) scenario_db'ye yazıldığını kanıtla.
# ==============================================================================
set -euo pipefail

SCENARIO_ID="10000000-0000-0000-0000-000000000001"
DOCKER_BIN="${DOCKER:-docker}"

get_pos_count() {
  "${DOCKER_BIN}" exec kalkan-postgres psql -t -A -U scenario_user -d scenario_db \
    -c "SELECT count(*) FROM unit_position;" | tr -d '[:space:]'
}

send_batch() {
  local prefix="$1"
  local count="$2"
  local ts_sec="$3"
  local payload="["
  for i in $(seq 1 "${count}"); do
    local uid
    uid=$(printf "88000000-0000-0000-0000-%012d" "$((ts_sec * 100 + i))")
    local lat
    lat=$(awk -v idx="${i}" 'BEGIN { printf "%.6f", 39.90 + idx * 0.001 }')
    local lon
    lon=$(awk -v idx="${i}" 'BEGIN { printf "%.6f", 32.84 + idx * 0.001 }')
    [[ "${i}" -gt 1 ]] && payload+=","
    payload+="{\"scenarioId\":\"${SCENARIO_ID}\",\"unitId\":\"${uid}\",\"callsign\":\"${prefix}-${i}\",\"unitType\":\"vehicle\",\"lat\":${lat},\"lon\":${lon},\"altitudeM\":920,\"speedMps\":8,\"recordedAt\":\"2026-12-10T14:00:$(printf '%02d' "${ts_sec}")Z\"}"
  done
  payload+="]"
  curl -sf -X POST http://localhost:8084/api/telemetry/positions \
    -H "Content-Type: application/json" \
    -d "${payload}"
  echo ""
}

BEFORE=$(get_pos_count)
echo "[CHAOS-NFR07] Baslangic unit_position satiri: ${BEFORE}"

echo "[CHAOS-NFR07] Adim 1: scenario-svc ayaktayken 10 konum gonderiliyor..."
send_batch "PRE" 10 10
sleep 2

echo "[CHAOS-NFR07] Adim 2: kalkan-scenario-svc BILEREK OLDURULUYOR (docker kill)!"
"${DOCKER_BIN}" kill kalkan-scenario-svc >/dev/null

echo "[CHAOS-NFR07] Adim 3: scenario-svc OLUYKEN 20 yeni konum gonderiliyor (Kafka tamponu)..."
send_batch "DOWN" 20 20
sleep 1

echo "[CHAOS-NFR07] Adim 4: kalkan-scenario-svc yeniden baslatiliyor (docker start)..."
"${DOCKER_BIN}" start kalkan-scenario-svc >/dev/null

echo "[CHAOS-NFR07] Adim 5: Kurtarma ve Kafka tuketimi bekleniyor (SIGKILL sonrasi varsayilan 45 sn session.timeout.ms rebalance dahil)..."
EXPECTED=$((BEFORE + 30))
for _ in $(seq 1 65); do
  NOW=$(get_pos_count)
  if [[ "${NOW}" -ge "${EXPECTED}" ]]; then
    echo "[CHAOS-NFR07] BASARILI! Baslangic=${BEFORE}, Beklenen=${EXPECTED}, Olculen=${NOW} -> 0 VERI KAYBI (NFR-07 PASS)!"
    exit 0
  fi
  sleep 1
done

FINAL=$(get_pos_count)
echo "[CHAOS-NFR07] HATA: Beklenen=${EXPECTED}, Olculen=${FINAL}" >&2
exit 1
