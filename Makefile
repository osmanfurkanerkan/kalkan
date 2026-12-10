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

.PHONY: help up down restart status logs clean kafka-smoke db-check proto-check build-sensor-ingest test-sensor-ingest build-signal-sim test-signal-sim faz1-e2e build-spectrum-query test-spectrum-query faz2-e2e build-dsp test-dsp faz3-e2e build-ml test-ml ml-train-eval build-detector test-detector faz4-e2e build-classifier test-classifier ml-train-classifier build-anomaly test-anomaly faz5-e2e build-alert test-alert build-ui faz6-mvp1 build-dsp-rs test-dsp-rs bench-dsp-rs build-sensor-ingest-rs test-sensor-ingest-rs faz7-rust-e2e build-telemetry test-telemetry build-scenario test-scenario build-unit-sim test-unit-sim faz8-e2e build-propagation test-propagation build-optimizer test-optimizer faz9-bench build-netsim test-netsim build-orchestrator test-orchestrator faz10-mvp2 build-gateway test-gateway helm-lint chaos-nfr07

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

build-spectrum-query: ## spectrum-query-svc (Java 21 / Spring Boot) Docker imajını derler
	$(DOCKER) build -t kalkan-spectrum-query-svc:dev -f services/spectrum-query-svc/Dockerfile .

test-spectrum-query: ## spectrum-query-svc JUnit 5 birim ve controller testlerini Gradle/JDK21 container içinde çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_gradle_cache:/home/gradle/.gradle \
		-w /workspace/services/spectrum-query-svc \
		gradle:8.11-jdk21 \
		gradle --no-daemon test

faz2-e2e: build-spectrum-query build-sensor-ingest ## Faz 2 canlı Kafka -> spectrum-query-svc (Java) -> PostgreSQL/TimescaleDB + idempotency doğrulaması
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.frames.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.detections.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.detected.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.cleared.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net \
		-p 8082:8082 \
		-e POSTGRES_HOST=postgres \
		-e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 \
		kalkan-spectrum-query-svc:dev

build-dsp: ## dsp-svc (Python 3.12 STFT/FFT) Docker imajını derler
	$(DOCKER) build -t kalkan-dsp-svc:dev -f services/dsp-svc/Dockerfile .

test-dsp: build-dsp ## dsp-svc STFT ve Claim-Check testlerini Python 3.12 container içinde çalıştırır
	$(DOCKER) run --rm kalkan-dsp-svc:dev pytest --cov-fail-under=70

faz3-e2e: build-sensor-ingest build-signal-sim build-dsp build-spectrum-query ## Faz 3 tam çok dilli zincir (signal-sim -> sensor-ingest -> dsp-svc -> spectrum-query-svc -> Postgres)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.iq.blocks.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.frames.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.detections.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.detected.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.cleared.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-dsp-svc kalkan-sensor-ingest kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net -p 8082:8082 -e POSTGRES_HOST=postgres -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-spectrum-query-svc:dev
	$(DOCKER) run -d --name kalkan-dsp-svc --network kalkan-net -p 8002:8002 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-dsp-svc:dev
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net -p 50051:50051 -p 8001:8001 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e INGEST_BLOCK_SAMPLES=65536 kalkan-sensor-ingest:dev

build-ml: ## Faz 4 YOLO11n eğitim ve değerlendirme Docker imajını derler
	$(DOCKER) build -t kalkan-ml:dev -f ml/Dockerfile .

test-ml: build-ml ## ML veri seti ve IoU/AP@0.5 birim testlerini çalıştırır
	$(DOCKER) run --rm kalkan-ml:dev pytest ml/tests -v

ml-train-eval: build-ml ## Sentetik spektrogram veri seti üretir, YOLO11n eğitir, ONNX'e çevirip mAP@0.5 ölçer
	mkdir -p ml/datasets/generated ml/artifacts
	$(DOCKER) run --rm --network kalkan-net \
		-v "$(CURDIR)/ml/datasets/generated:/app/ml/datasets/generated" \
		-v "$(CURDIR)/ml/artifacts:/app/ml/artifacts" \
		kalkan-ml:dev /bin/sh -c "\
		python ml/datasets/generate_yolo_dataset.py --out ml/datasets/generated/yolo_v1 --train 240 --val 60 --test 60 --seed 42 && \
		python ml/training/train_yolo.py --data ml/datasets/generated/yolo_v1/dataset.yaml --epochs 20 --imgsz 320 --batch 16 --out-dir ml/artifacts/yolo11n-v1 --model-version yolo11n-v1 --upload-minio && \
		python ml/evaluation/eval_detector.py --onnx ml/artifacts/yolo11n-v1/best.onnx --dataset ml/datasets/generated/yolo_v1 --imgsz 320 --out-json ml/artifacts/yolo11n-v1/eval_report.json"

build-detector: ## detector-svc (Python 3.12 + ONNX Runtime YOLO11n) Docker imajını derler
	$(DOCKER) build -t kalkan-detector-svc:dev -f services/detector-svc/Dockerfile .

test-detector: build-detector ## detector-svc birim ve koordinat/NMS testlerini Python 3.12 container içinde çalıştırır
	$(DOCKER) run --rm kalkan-detector-svc:dev pytest --cov-fail-under=70

faz4-e2e: build-sensor-ingest build-signal-sim build-dsp build-detector build-spectrum-query ## Faz 4 tam 5 servisli zincir (signal-sim -> sensor-ingest -> dsp-svc -> detector-svc -> spectrum-query-svc -> Postgres)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.iq.blocks.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.frames.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.detections.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.detected.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.cleared.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-detector-svc kalkan-dsp-svc kalkan-sensor-ingest kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net -p 8082:8082 -e POSTGRES_HOST=postgres -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-spectrum-query-svc:dev
	$(DOCKER) run -d --name kalkan-detector-svc --network kalkan-net -p 8003:8003 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e DETECTOR_MODEL_VERSION=yolo11n-v1 -e DETECTOR_MODEL_KEY=detector/yolo11n-v1/best.onnx kalkan-detector-svc:dev
	$(DOCKER) run -d --name kalkan-dsp-svc --network kalkan-net -p 8002:8002 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-dsp-svc:dev
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net -p 50051:50051 -p 8001:8001 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e INGEST_BLOCK_SAMPLES=65536 kalkan-sensor-ingest:dev

build-classifier: ## classifier-svc (Python 3.12 + gRPC + ONNX Runtime) Docker imajını derler
	$(DOCKER) build -t kalkan-classifier-svc:dev -f services/classifier-svc/Dockerfile .

test-classifier: build-classifier ## classifier-svc RF öznitelik ve gRPC testlerini çalıştırır
	$(DOCKER) run --rm kalkan-classifier-svc:dev pytest --cov-fail-under=70

ml-train-classifier: build-classifier ## Hafif RF modülasyon ONNX modelini (~2 sn, CPU-dostu) eğitir ve MinIO'ya yükler
	mkdir -p ml/artifacts/modcls-v1
	$(DOCKER) run --rm --network kalkan-net \
		-v "$(CURDIR):/workspace" \
		-w /workspace \
		-e PYTHONPATH="/workspace/services/classifier-svc/src:/workspace/services/signal-sim/src" \
		kalkan-classifier-svc:dev /bin/sh -c "\
		pip install --quiet --no-cache-dir onnx==1.17.0 PyYAML==6.0.2 && \
		python ml/training/train_classifier.py --samples-per-class 600 --out-dir ml/artifacts/modcls-v1 --model-version modcls-v1 --upload-minio"

build-anomaly: ## anomaly-svc (Python 3.12 + Redis kayan pencere) Docker imajını derler
	$(DOCKER) build -t kalkan-anomaly-svc:dev -f services/anomaly-svc/Dockerfile .

test-anomaly: build-anomaly ## anomaly-svc histerezis ve NFR-05 Altın Senaryo testlerini çalıştırır
	$(DOCKER) run --rm kalkan-anomaly-svc:dev pytest --cov-fail-under=70

faz5-e2e: build-sensor-ingest build-signal-sim build-dsp build-detector build-classifier build-anomaly build-spectrum-query ## Faz 5 tam 7 servisli zincir (+ classifier gRPC + anomaly Redis -> Java DB)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.iq.blocks.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.frames.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.detections.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.detected.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.cleared.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-anomaly-svc kalkan-classifier-svc kalkan-detector-svc kalkan-dsp-svc kalkan-sensor-ingest kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net -p 8082:8082 -e POSTGRES_HOST=postgres -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-spectrum-query-svc:dev
	$(DOCKER) run -d --name kalkan-classifier-svc --network kalkan-net -p 50052:50052 -p 8004:8004 -e MINIO_ENDPOINT=http://minio:9000 kalkan-classifier-svc:dev
	$(DOCKER) run -d --name kalkan-anomaly-svc --network kalkan-net -p 8005:8005 -e REDIS_URL=redis://redis:6379/0 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-anomaly-svc:dev
	$(DOCKER) run -d --name kalkan-detector-svc --network kalkan-net -p 8003:8003 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e DETECTOR_MODEL_VERSION=yolo11n-v1 -e DETECTOR_MODEL_KEY=detector/yolo11n-v1/best.onnx -e CLASSIFIER_GRPC_TARGET=kalkan-classifier-svc:50052 kalkan-detector-svc:dev
	$(DOCKER) run -d --name kalkan-dsp-svc --network kalkan-net -p 8002:8002 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-dsp-svc:dev
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net -p 50051:50051 -p 8001:8001 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e INGEST_BLOCK_SAMPLES=65536 kalkan-sensor-ingest:dev

build-alert: ## alert-svc (C# / .NET 8 + EF Core + Outbox + SignalR) Docker imajını derler
	$(DOCKER) build -t kalkan-alert-svc:dev -f services/alert-svc/Dockerfile .

test-alert: ## alert-svc xUnit testlerini .NET 8 SDK container içinde çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_nuget_cache:/root/.nuget/packages \
		-w /workspace/services/alert-svc \
		mcr.microsoft.com/dotnet/sdk:8.0 \
		dotnet test AlertSvc.sln --verbosity normal

build-ui: ## c2-ui (Next.js / React + Leaflet + SignalR) Docker imajını derler
	$(DOCKER) build -t kalkan-c2-ui:dev -f apps/c2-ui/Dockerfile apps/c2-ui

faz6-mvp1: build-sensor-ingest build-signal-sim build-dsp build-detector build-classifier build-anomaly build-spectrum-query build-alert build-ui ## Faz 6 🎯 MVP-1: Tüm Modül A + C# alert-svc + canlı C2 arayüzü (:3001)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.iq.blocks.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.frames.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic spectrum.detections.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.detected.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic ew.jamming.cleared.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic alerts.raised.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-c2-ui kalkan-alert-svc kalkan-anomaly-svc kalkan-classifier-svc kalkan-detector-svc kalkan-dsp-svc kalkan-sensor-ingest kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net -p 8082:8082 -e POSTGRES_HOST=postgres -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-spectrum-query-svc:dev
	$(DOCKER) run -d --name kalkan-alert-svc --network kalkan-net -p 8083:8083 -e POSTGRES_HOST=postgres -e REDIS_CONNECTION=redis:6379 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-alert-svc:dev
	$(DOCKER) run -d --name kalkan-classifier-svc --network kalkan-net -p 50052:50052 -p 8004:8004 -e MINIO_ENDPOINT=http://minio:9000 kalkan-classifier-svc:dev
	$(DOCKER) run -d --name kalkan-anomaly-svc --network kalkan-net -p 8005:8005 -e REDIS_URL=redis://redis:6379/0 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-anomaly-svc:dev
	$(DOCKER) run -d --name kalkan-detector-svc --network kalkan-net -p 8003:8003 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e DETECTOR_MODEL_VERSION=yolo11n-v1 -e DETECTOR_MODEL_KEY=detector/yolo11n-v1/best.onnx -e CLASSIFIER_GRPC_TARGET=kalkan-classifier-svc:50052 kalkan-detector-svc:dev
	$(DOCKER) run -d --name kalkan-dsp-svc --network kalkan-net -p 8002:8002 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-dsp-svc:dev
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net -p 50051:50051 -p 8001:8001 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e INGEST_BLOCK_SAMPLES=65536 kalkan-sensor-ingest:dev
	$(DOCKER) run -d --name kalkan-c2-ui --network kalkan-net -p 3001:3001 kalkan-c2-ui:dev

build-dsp-rs: ## dsp-svc-rs (Rust 1.83 STFT/FFT) Docker imajını derler
	$(DOCKER) build -t kalkan-dsp-svc-rs:dev -f services/dsp-svc-rs/Dockerfile .

test-dsp-rs: ## dsp-svc-rs Rust birim testlerini çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_cargo_cache:/usr/local/cargo/registry \
		-w /workspace/services/dsp-svc-rs \
		rust:1-slim-bookworm /bin/sh -c "\
		apt-get update -qq && apt-get install -y -qq cmake make g++ pkg-config protobuf-compiler >/dev/null && \
		cargo test"

bench-dsp-rs: build-dsp-rs ## Saf Rust STFT + Inferno PNG benchmark'ı (200 blok = 100 MB, NFR-03 >= 3x)
	$(DOCKER) run --rm kalkan-dsp-svc-rs:dev /usr/local/bin/dsp_bench

build-sensor-ingest-rs: ## sensor-ingest-rs (Rust 1.83 gRPC + Claim-Check) Docker imajını derler
	$(DOCKER) build -t kalkan-sensor-ingest-rs:dev -f services/sensor-ingest-rs/Dockerfile .

test-sensor-ingest-rs: ## sensor-ingest-rs Rust birim testlerini çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_cargo_cache:/usr/local/cargo/registry \
		-w /workspace/services/sensor-ingest-rs \
		rust:1-slim-bookworm /bin/sh -c "\
		apt-get update -qq && apt-get install -y -qq cmake make g++ pkg-config protobuf-compiler >/dev/null && \
		cargo test"

faz7-rust-e2e: build-sensor-ingest-rs build-dsp-rs build-signal-sim build-detector build-classifier build-anomaly build-spectrum-query build-alert ## Faz 7 Tak-Çıkar Rust E2E (Rust ingest + Rust dsp -> Python YOLO/cls/anomaly -> Java + C#)
	$(DOCKER) rm -f kalkan-alert-svc kalkan-anomaly-svc kalkan-classifier-svc kalkan-detector-svc kalkan-dsp-svc kalkan-sensor-ingest kalkan-spectrum-query-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-spectrum-query-svc --network kalkan-net -p 8082:8082 -e POSTGRES_HOST=postgres -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-spectrum-query-svc:dev
	$(DOCKER) run -d --name kalkan-alert-svc --network kalkan-net -p 8083:8083 -e POSTGRES_HOST=postgres -e REDIS_CONNECTION=redis:6379 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-alert-svc:dev
	$(DOCKER) run -d --name kalkan-classifier-svc --network kalkan-net -p 50052:50052 -p 8004:8004 -e MINIO_ENDPOINT=http://minio:9000 kalkan-classifier-svc:dev
	$(DOCKER) run -d --name kalkan-anomaly-svc --network kalkan-net -p 8005:8005 -e REDIS_URL=redis://redis:6379/0 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-anomaly-svc:dev
	$(DOCKER) run -d --name kalkan-detector-svc --network kalkan-net -p 8003:8003 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e DETECTOR_MODEL_VERSION=yolo11n-v1 -e DETECTOR_MODEL_KEY=detector/yolo11n-v1/best.onnx -e CLASSIFIER_GRPC_TARGET=kalkan-classifier-svc:50052 kalkan-detector-svc:dev
	$(DOCKER) run -d --name kalkan-dsp-svc --network kalkan-net -p 8002:8002 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-dsp-svc-rs:dev
	$(DOCKER) run -d --name kalkan-sensor-ingest --network kalkan-net -p 50051:50051 -p 8001:8001 -e MINIO_ENDPOINT=http://minio:9000 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e INGEST_BLOCK_SAMPLES=65536 kalkan-sensor-ingest-rs:dev

build-telemetry: ## telemetry-gateway (Go 1.23 goroutine + Redis GEO + Kafka) Docker imajını derler
	$(DOCKER) build -t kalkan-telemetry-gateway:dev -f services/telemetry-gateway/Dockerfile .

test-telemetry: ## telemetry-gateway Go birim testlerini çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR)/services/telemetry-gateway:/workspace" \
		-v kalkan_go_cache:/go/pkg/mod \
		-w /workspace \
		golang:1.23-alpine \
		go test -v ./...

build-scenario: ## scenario-svc (Java 21 + PostGIS + TimescaleDB + Redis Cache-Aside) Docker imajını derler
	$(DOCKER) build -t kalkan-scenario-svc:dev -f services/scenario-svc/Dockerfile .

test-scenario: ## scenario-svc JUnit 5 testlerini Gradle container içinde çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_gradle_cache:/home/gradle/.gradle \
		-w /workspace/services/scenario-svc \
		gradle:8.11-jdk21 \
		gradle --no-daemon test

build-unit-sim: ## unit-sim (Python 3.12 — 50 hareketli taktik birim) Docker imajını derler
	$(DOCKER) build -t kalkan-unit-sim:dev -f services/unit-sim/Dockerfile .

test-unit-sim: build-unit-sim ## unit-sim pytest testlerini çalıştırır (NFR-15 >= %70)
	$(DOCKER) run --rm --entrypoint pytest \
		-v "$(CURDIR)/services/unit-sim/tests:/app/tests:ro" \
		kalkan-unit-sim:dev --cov=unit_sim --cov-fail-under=70

faz8-e2e: build-telemetry build-scenario build-unit-sim ## Faz 8 Modül B canlı 50 birim E2E (Go telemetry-gateway + Java scenario-svc + unit-sim)
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic units.positions.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-telemetry-gateway kalkan-scenario-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-telemetry-gateway --network kalkan-net -p 8084:8084 -e REDIS_ADDR=redis:6379 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-telemetry-gateway:dev
	$(DOCKER) run -d --name kalkan-scenario-svc --network kalkan-net -p 8085:8085 -e POSTGRES_HOST=postgres -e REDIS_HOST=redis -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-scenario-svc:dev

build-propagation: ## propagation-svc (Python 3.12 — FSPL + DEM Knife-Edge + Jammer SINR) Docker imajını derler
	$(DOCKER) build -t kalkan-propagation-svc:dev -f services/propagation-svc/Dockerfile .

test-propagation: build-propagation ## propagation-svc pytest ve kapsama testlerini çalıştırır (NFR-15 >= %70)
	$(DOCKER) run --rm \
		-v "$(CURDIR)/services/propagation-svc/tests:/app/tests:ro" \
		kalkan-propagation-svc:dev pytest --cov=propagation_svc --cov-fail-under=70

build-optimizer: ## optimizer-svc (Python 3.12 — Random, Greedy, Genetik Algoritma) Docker imajını derler
	$(DOCKER) build -t kalkan-optimizer-svc:dev -f services/optimizer-svc/Dockerfile .

test-optimizer: build-optimizer ## optimizer-svc pytest ve kapsama testlerini çalıştırır (NFR-15 >= %70)
	$(DOCKER) run --rm \
		-v "$(CURDIR)/services/optimizer-svc/tests:/app/tests:ro" \
		kalkan-optimizer-svc:dev pytest --cov=optimizer_svc --cov-fail-under=70

faz9-bench: build-propagation build-optimizer ## Faz 9: propagation-svc + optimizer-svc ayağa kaldırıp 3 senaryo x 3 algoritma benchmark'ı koşar
	$(DOCKER) rm -f kalkan-propagation-svc kalkan-optimizer-svc >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-propagation-svc --network kalkan-net -p 8006:8006 kalkan-propagation-svc:dev
	$(DOCKER) run -d --name kalkan-optimizer-svc --network kalkan-net -p 8007:8007 -e PROPAGATION_SVC_URL=http://kalkan-propagation-svc:8006 kalkan-optimizer-svc:dev
	sleep 3
	$(DOCKER) run --rm --network kalkan-net kalkan-optimizer-svc:dev python -m optimizer_svc.benchmark --propagation-url http://kalkan-propagation-svc:8006 --optimizer-url http://kalkan-optimizer-svc:8007

build-netsim: ## netsim-svc (Python 3.12 + NetworkX çok-sekmeli ağ simülatörü) Docker imajını derler
	$(DOCKER) build -t kalkan-netsim-svc:dev -f services/netsim-svc/Dockerfile .

test-netsim: build-netsim ## netsim-svc pytest ve kapsama testlerini çalıştırır (NFR-15 >= %70)
	$(DOCKER) run --rm \
		-v "$(CURDIR)/services/netsim-svc/tests:/app/tests:ro" \
		kalkan-netsim-svc:dev pytest --cov=netsim_svc --cov-fail-under=70

build-orchestrator: ## mission-orchestrator (Java 21 + Saga + Redis kilit) Docker imajını derler
	$(DOCKER) build -t kalkan-mission-orchestrator:dev -f services/mission-orchestrator/Dockerfile .

test-orchestrator: ## mission-orchestrator JUnit 5 Saga testlerini Gradle container içinde çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR):/workspace" \
		-v kalkan_gradle_cache:/home/gradle/.gradle \
		-w /workspace/services/mission-orchestrator \
		gradle:8.11-jdk21 \
		gradle --no-daemon test

faz10-mvp2: build-telemetry build-scenario build-unit-sim build-propagation build-optimizer build-netsim build-orchestrator ## Faz 10 🎯 MVP-2 Kapalı Döngü: Tüm Modül B zincirini canlı ayağa kaldırır
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic units.positions.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic planning.plan.proposed.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic planning.plan.approved.v1 --partitions 3 --replication-factor 1
	$(DOCKER) exec kalkan-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic planning.plan.failed.v1 --partitions 3 --replication-factor 1
	$(DOCKER) rm -f kalkan-mission-orchestrator kalkan-netsim-svc kalkan-optimizer-svc kalkan-propagation-svc kalkan-scenario-svc kalkan-telemetry-gateway >/dev/null 2>&1 || true
	$(DOCKER) run -d --name kalkan-telemetry-gateway --network kalkan-net -p 8084:8084 -e REDIS_ADDR=redis:6379 -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-telemetry-gateway:dev
	$(DOCKER) run -d --name kalkan-scenario-svc --network kalkan-net -p 8085:8085 -e POSTGRES_HOST=postgres -e REDIS_HOST=redis -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 kalkan-scenario-svc:dev
	$(DOCKER) run -d --name kalkan-propagation-svc --network kalkan-net -p 8006:8006 kalkan-propagation-svc:dev
	$(DOCKER) run -d --name kalkan-optimizer-svc --network kalkan-net -p 8007:8007 -e PROPAGATION_SVC_URL=http://kalkan-propagation-svc:8006 kalkan-optimizer-svc:dev
	$(DOCKER) run -d --name kalkan-netsim-svc --network kalkan-net -p 8008:8008 kalkan-netsim-svc:dev
	$(DOCKER) run -d --name kalkan-mission-orchestrator --network kalkan-net -p 8086:8086 -e POSTGRES_HOST=postgres -e REDIS_HOST=redis -e KAFKA_BOOTSTRAP_SERVERS=kafka:29092 -e SCENARIO_SVC_URL=http://kalkan-scenario-svc:8085 -e PROPAGATION_SVC_URL=http://kalkan-propagation-svc:8006 -e OPTIMIZER_SVC_URL=http://kalkan-optimizer-svc:8007 -e NETSIM_SVC_URL=http://kalkan-netsim-svc:8008 kalkan-mission-orchestrator:dev

build-gateway: ## api-gateway (Go 1.23 JWT/RBAC + Redis Rate Limit + Trace) Docker imajını derler
	$(DOCKER) build -t kalkan-api-gateway:dev -f services/api-gateway/Dockerfile .

test-gateway: ## api-gateway Go birim testlerini çalıştırır
	$(DOCKER) run --rm \
		-v "$(CURDIR)/services/api-gateway:/workspace" \
		-v kalkan_go_cache:/go/pkg/mod \
		-w /workspace \
		golang:1.23-alpine \
		go test -v ./...

helm-lint: ## deploy/helm/kalkan Kubernetes Helm v3 chart'ını doğrular
	$(DOCKER) run --rm \
		-v "$(CURDIR)/deploy/helm/kalkan:/chart:ro" \
		alpine/helm:3.16.3 lint /chart

chaos-nfr07: ## NFR-07 Kaos testi: scenario-svc öldürülürken 0 veri kaybını doğrular
	chmod +x tools/chaos/test_resilience_nfr07.sh
	DOCKER="$(DOCKER)" ./tools/chaos/test_resilience_nfr07.sh
