# ==============================================================================
# KALKAN — Proje Komutları (Makefile)
# [NEDEN] Tüm geliştirme ve altyapı komutlarını tek, akılda kalıcı girişte toplamak.
# ==============================================================================

# [NEDEN] macOS'ta Docker Desktop ikili dosyaları (docker ve docker-credential-desktop)
#         /Applications/Docker.app/Contents/Resources/bin altında durur.
#         export PATH alt süreçlere (docker-credential-desktop), DOCKER ise GNU Make'e yolu verir.
export PATH  := $(PATH):/Applications/Docker.app/Contents/Resources/bin:$(HOME)/.docker/bin
DOCKER       := $(shell command -v docker 2>/dev/null || echo /Applications/Docker.app/Contents/Resources/bin/docker)
COMPOSE_FILE := deploy/compose/docker-compose.yml
ENV_FILE     := .env

.PHONY: help up down restart status logs clean kafka-smoke db-check proto-check build-sensor-ingest test-sensor-ingest build-signal-sim test-signal-sim faz1-e2e

help: ## Kullanılabilir komutları listeler
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

up: ## Yerel altyapıyı (Kafka, Postgres, Redis, MinIO, Prometheus, Grafana) başlatır
	@if [ ! -f "$(ENV_FILE)" ]; then echo "[DİKKAT] .env bulunamadı. Önce: cp .env.example .env"; exit 1; fi
	$(DOCKER) compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) up -d

down: ## Yerel altyapıyı durdurur (veriler volume'larda saklanır)
	$(DOCKER) compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) down

clean: ## Altyapıyı ve yerel veritabanı/Kafka volume'larını tamamen sıfırlar
	$(DOCKER) compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) down -v

restart: down up ## Altyapıyı yeniden başlatır

status: ## Çalışan container'ların sağlık durumunu gösterir
	$(DOCKER) compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) ps

logs: ## Tüm altyapı loglarını canlı izler (Ctrl+C ile çık)
	$(DOCKER) compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) logs -f --tail=100

kafka-smoke: ## Kafka'ya örnek bir mesaj yazıp geri okuyarak çalıştığını doğrular
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic kalkan.smoke.v1 --partitions 3 --replication-factor 1
	@echo "kalkan-hello-world" | $(DOCKER) exec -i kalkan-kafka /opt/kafka/bin/kafka-console-producer.sh --bootstrap-server localhost:9092 --topic kalkan.smoke.v1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic kalkan.smoke.v1 --from-beginning --max-messages 1 --timeout-ms 5000

db-check: ## 4 servis veritabanının ve PostGIS/TimescaleDB eklentilerinin hazır olduğunu doğrular
	$(DOCKER) exec kalkan-postgres psql -U kalkan_admin -d postgres -c "\l"
	$(DOCKER) exec kalkan-postgres psql -U kalkan_admin -d spectrum_db -c "SELECT extname, extversion FROM pg_extension WHERE extname IN ('postgis','timescaledb');"

proto-check: ## contracts/proto altındaki tüm .proto dosyalarını Buf ile doğrular (lint + build)
	@if command -v buf >/dev/null 2>&1; then \
		cd contracts/proto && buf lint && buf build; \
	else \
		$(DOCKER) run --rm -v "$(CURDIR)/contracts/proto:/workspace" -w /workspace bufbuild/buf:1.47.2 lint && \
		$(DOCKER) run --rm -v "$(CURDIR)/contracts/proto:/workspace" -w /workspace bufbuild/buf:1.47.2 build; \
	fi

build-sensor-ingest: ## sensor-ingest Python Docker imajını derler
	$(DOCKER) build -t kalkan-sensor-ingest:dev -f services/sensor-ingest/Dockerfile .

test-sensor-ingest: build-sensor-ingest ## sensor-ingest birim ve gRPC testlerini Python 3.12 container içinde çalıştırır
	$(DOCKER) run --rm kalkan-sensor-ingest:dev pytest --cov-fail-under=70

build-signal-sim: ## signal-sim Python Docker imajını derler
	$(DOCKER) build -t kalkan-signal-sim:dev -f services/signal-sim/Dockerfile .

test-signal-sim: build-signal-sim ## signal-sim birim ve 3 sensörlü gRPC testlerini çalıştırır
	$(DOCKER) run --rm kalkan-signal-sim:dev pytest --cov-fail-under=70

faz1-e2e: build-sensor-ingest build-signal-sim ## Faz 1 canlı uçtan uca demo (3 sensör -> sensor-ingest -> MinIO + Kafka)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.iq.blocks.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-sensor-ingest >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net \
		-p 50051:50051 -p 8001:8001 \
		-e MINIO_ENDPOINT=http://minio:9000 \
		-e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
		-e INGEST_BLOCK_SAMPLES=65536 \
		kalkan-sensor-ingest:dev
	@sleep 2
	$(DOCKER) run --rm --network kalkan-net \
		-v "$(CURDIR)/tmp:/out" \
		kalkan-signal-sim:dev \
		python -m signal_sim.main --scenario /app/scenarios/faz1_demo.yaml --target kalkan-sensor-ingest:50051 --gt-output /out/ground_truth.jsonl
