package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"strings"
	"syscall"
	"time"

	"github.com/osmanfurkanerkan/kalkan/services/telemetry-gateway/internal/proto"
	"github.com/osmanfurkanerkan/kalkan/services/telemetry-gateway/internal/telemetry"
)

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func withCORS(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Access-Control-Allow-Origin", "*")
		w.Header().Set("Access-Control-Allow-Headers", "Content-Type")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}
		next(w, r)
	}
}

func main() {
	port := envOr("TELEMETRY_HTTP_PORT", "8084")
	redisAddr := envOr("REDIS_ADDR", "localhost:6379")
	brokers := strings.Split(envOr("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"), ",")
	topic := envOr("KAFKA_TOPIC_UNIT_POSITIONS", "units.positions.v1")

	geo := telemetry.NewRedisGeoStore(redisAddr)
	producer := telemetry.NewKafkaProducer(brokers, topic)
	defer producer.Close()

	pipeline := telemetry.NewPipeline(
		telemetry.NewValidator(150.0),
		geo,
		producer,
		4096,
		50,
		200*time.Millisecond,
	)

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()
	go pipeline.Run(ctx)

	mux := http.NewServeMux()
	mux.HandleFunc("/health", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok","service":"telemetry-gateway","lang":"go"}`))
	})
	mux.HandleFunc("/ready", func(w http.ResponseWriter, r *http.Request) {
		if err := geo.Ping(r.Context()); err != nil {
			http.Error(w, `{"status":"not_ready"}`, http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ready"}`))
	})
	mux.HandleFunc("/metrics", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		_, _ = w.Write([]byte(pipeline.Metrics.RenderPrometheus()))
	})

	// POST /api/telemetry/positions — hem tekil obje hem JSON dizisi kabul eder
	mux.HandleFunc("/api/telemetry/positions", withCORS(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			http.Error(w, "method not allowed", http.StatusMethodNotAllowed)
			return
		}
		var raw json.RawMessage
		if err := json.NewDecoder(r.Body).Decode(&raw); err != nil {
			http.Error(w, "gecersiz JSON", http.StatusBadRequest)
			return
		}

		var items []proto.UnitPosition
		trimmed := strings.TrimSpace(string(raw))
		if strings.HasPrefix(trimmed, "[") {
			if err := json.Unmarshal(raw, &items); err != nil {
				http.Error(w, "gecersiz konum dizisi", http.StatusBadRequest)
				return
			}
		} else {
			var single proto.UnitPosition
			if err := json.Unmarshal(raw, &single); err != nil {
				http.Error(w, "gecersiz konum nesnesi", http.StatusBadRequest)
				return
			}
			items = []proto.UnitPosition{single}
		}

		accepted, rejected, dropped := 0, 0, 0
		for _, item := range items {
			code, err := pipeline.Enqueue(item)
			switch {
			case err == nil:
				accepted++
			case code == http.StatusTooManyRequests:
				dropped++
			default:
				rejected++
			}
		}

		status := http.StatusAccepted
		if dropped > 0 && accepted == 0 {
			status = http.StatusTooManyRequests
		} else if accepted == 0 && rejected > 0 {
			status = http.StatusBadRequest
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(status)
		_ = json.NewEncoder(w).Encode(map[string]int{
			"accepted": accepted,
			"rejected": rejected,
			"dropped":  dropped,
		})
	}))

	mux.HandleFunc("/api/telemetry/units", withCORS(func(w http.ResponseWriter, r *http.Request) {
		scenarioID := r.URL.Query().Get("scenarioId")
		if scenarioID == "" {
			scenarioID = "default"
		}
		units, err := geo.ListUnits(r.Context(), scenarioID)
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadGateway)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(units)
	}))

	mux.HandleFunc("/api/telemetry/nearby", withCORS(func(w http.ResponseWriter, r *http.Request) {
		q := r.URL.Query()
		scenarioID := q.Get("scenarioId")
		lat, err1 := strconv.ParseFloat(q.Get("lat"), 64)
		lon, err2 := strconv.ParseFloat(q.Get("lon"), 64)
		radiusM, err3 := strconv.ParseFloat(q.Get("radiusM"), 64)
		if scenarioID == "" || err1 != nil || err2 != nil || err3 != nil || radiusM <= 0 {
			http.Error(w, "scenarioId, lat, lon, radiusM zorunludur", http.StatusBadRequest)
			return
		}
		units, err := geo.FindNearby(r.Context(), scenarioID, lat, lon, radiusM)
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadGateway)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(units)
	}))

	srv := &http.Server{
		Addr:              ":" + port,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		log.Printf(`{"level":"INFO","service":"telemetry-gateway","msg":"Go telemetri ag gecidi baslatildi (:%s, redis=%s)"}`, port, redisAddr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("HTTP sunucu hatasi: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
}
