package main

import (
	"context"
	"log"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"github.com/osmanfurkanerkan/kalkan/services/api-gateway/internal/gateway"
)

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func mustURL(raw string) *url.URL {
	u, err := url.Parse(raw)
	if err != nil {
		log.Fatalf("gecersiz hedef URL %s: %v", raw, err)
	}
	return u
}

func main() {
	port := envOr("GATEWAY_HTTP_PORT", "8080")
	redisAddr := envOr("REDIS_ADDR", "localhost:6379")
	jwtSecret := os.Getenv("GATEWAY_JWT_SECRET")
	authEnforced := envOr("GATEWAY_AUTH_ENFORCED", "true") == "true" && jwtSecret != ""
	rateLimitPerMin, err := strconv.Atoi(envOr("GATEWAY_RATE_LIMIT_PER_MIN", "600"))
	if err != nil || rateLimitPerMin <= 0 {
		rateLimitPerMin = 600
	}

	routes := []gateway.RouteSpec{
		{Name: "spectrum", Prefix: "/api/spectrum/", StripPrefix: "/api/spectrum", Target: mustURL(envOr("SPECTRUM_SVC_URL", "http://localhost:8082"))},
		{Name: "alerts", Prefix: "/api/alerts", Target: mustURL(envOr("ALERT_SVC_URL", "http://localhost:8083"))},
		{Name: "telemetry", Prefix: "/api/telemetry", Target: mustURL(envOr("TELEMETRY_SVC_URL", "http://localhost:8084"))},
		{Name: "scenarios", Prefix: "/api/scenarios", Target: mustURL(envOr("SCENARIO_SVC_URL", "http://localhost:8085"))},
		{Name: "plans", Prefix: "/api/plans", Target: mustURL(envOr("SCENARIO_SVC_URL", "http://localhost:8085"))},
		{Name: "orchestrator", Prefix: "/api/orchestrator", Target: mustURL(envOr("ORCHESTRATOR_SVC_URL", "http://localhost:8086"))},
	}

	verifier := &gateway.JWTVerifier{
		Secret:   []byte(jwtSecret),
		Enforced: authEnforced,
	}
	limiter := gateway.NewRedisRateLimiter(redisAddr, rateLimitPerMin, time.Minute)
	router := gateway.NewRouter(routes, verifier, limiter)

	srv := &http.Server{
		Addr:              ":" + port,
		Handler:           router,
		ReadHeaderTimeout: 5 * time.Second,
	}

	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	go func() {
		log.Printf(`{"level":"INFO","service":"api-gateway","msg":"Go API Gateway baslatildi (:%s, auth=%v, rateLimit=%d/min)"}`, port, authEnforced, rateLimitPerMin)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("Gateway HTTP hatasi: %v", err)
		}
	}()

	<-ctx.Done()
	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdownCtx)
}
