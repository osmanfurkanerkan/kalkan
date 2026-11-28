# ==============================================================================
# KALKAN — Proje Komutları (Makefile)
# [NEDEN] Tüm geliştirme ve altyapı komutlarını tek, akılda kalıcı girişte toplamak.
# ==============================================================================

COMPOSE_FILE := deploy/compose/docker-compose.yml
ENV_FILE     := .env

.PHONY: help up down restart status logs clean

help: ## Kullanılabilir komutları listeler
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

up: ## Yerel altyapıyı (Kafka, Postgres, Redis, MinIO, Prometheus, Grafana) başlatır
	@if [ ! -f "$(ENV_FILE)" ]; then echo "[DİKKAT] .env bulunamadı. Önce: cp .env.example .env"; exit 1; fi
	docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) up -d

down: ## Yerel altyapıyı durdurur (veriler volume'larda saklanır)
	docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) down

clean: ## Altyapıyı ve yerel veritabanı/Kafka volume'larını tamamen sıfırlar
	docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) down -v

restart: down up ## Altyapıyı yeniden başlatır

status: ## Çalışan container'ların sağlık durumunu gösterir
	docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) ps

logs: ## Tüm altyapı loglarını canlı izler (Ctrl+C ile çık)
	docker compose --env-file $(ENV_FILE) -f $(COMPOSE_FILE) logs -f --tail=100
