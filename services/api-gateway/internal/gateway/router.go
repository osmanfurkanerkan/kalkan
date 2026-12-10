package gateway

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strconv"
	"strings"
	"sync/atomic"
	"time"

	"github.com/google/uuid"
)

type RouteSpec struct {
	Name        string
	Prefix      string
	StripPrefix string
	Target      *url.URL
	Proxy       *httputil.ReverseProxy
}

type Metrics struct {
	RequestsTotal     atomic.Uint64
	AuthRejectedTotal atomic.Uint64
	ForbiddenTotal    atomic.Uint64
	RateLimitedTotal  atomic.Uint64
	UpstreamErrTotal  atomic.Uint64
	LatencyMicrosSum  atomic.Uint64
}

func (m *Metrics) RenderPrometheus() string {
	return fmt.Sprintf(
		"# HELP kalkan_gateway_requests_total Toplam API Gateway istegi\n"+
			"# TYPE kalkan_gateway_requests_total counter\n"+
			"kalkan_gateway_requests_total %d\n"+
			"# HELP kalkan_gateway_auth_rejected_total HTTP 401 ile reddedilen istekler\n"+
			"# TYPE kalkan_gateway_auth_rejected_total counter\n"+
			"kalkan_gateway_auth_rejected_total %d\n"+
			"# HELP kalkan_gateway_forbidden_total HTTP 403 RBAC engellemesi\n"+
			"# TYPE kalkan_gateway_forbidden_total counter\n"+
			"kalkan_gateway_forbidden_total %d\n"+
			"# HELP kalkan_gateway_rate_limited_total HTTP 429 hiz siniri engellemesi\n"+
			"# TYPE kalkan_gateway_rate_limited_total counter\n"+
			"kalkan_gateway_rate_limited_total %d\n"+
			"# HELP kalkan_gateway_upstream_errors_total Alt servis erisim hatalari\n"+
			"# TYPE kalkan_gateway_upstream_errors_total counter\n"+
			"kalkan_gateway_upstream_errors_total %d\n"+
			"# HELP kalkan_gateway_latency_microseconds_sum Toplam gecikme (us)\n"+
			"# TYPE kalkan_gateway_latency_microseconds_sum counter\n"+
			"kalkan_gateway_latency_microseconds_sum %d\n",
		m.RequestsTotal.Load(),
		m.AuthRejectedTotal.Load(),
		m.ForbiddenTotal.Load(),
		m.RateLimitedTotal.Load(),
		m.UpstreamErrTotal.Load(),
		m.LatencyMicrosSum.Load(),
	)
}

type Router struct {
	Routes   []RouteSpec
	Verifier *JWTVerifier
	Limiter  RateLimiter
	Metrics  *Metrics
}

func NewRouter(routes []RouteSpec, verifier *JWTVerifier, limiter RateLimiter) *Router {
	m := &Metrics{}
	for i := range routes {
		target := routes[i].Target
		strip := routes[i].StripPrefix
		proxy := httputil.NewSingleHostReverseProxy(target)
		origDirector := proxy.Director
		proxy.Director = func(req *http.Request) {
			origDirector(req)
			if strip != "" && strings.HasPrefix(req.URL.Path, strip) {
				req.URL.Path = "/api" + strings.TrimPrefix(req.URL.Path, strip)
			}
			req.Host = target.Host
		}
		proxy.ErrorHandler = func(w http.ResponseWriter, _ *http.Request, err error) {
			m.UpstreamErrTotal.Add(1)
			http.Error(w, `{"error":"upstream_unavailable"}`, http.StatusBadGateway)
		}
		routes[i].Proxy = proxy
	}
	return &Router{
		Routes:   routes,
		Verifier: verifier,
		Limiter:  limiter,
		Metrics:  m,
	}
}

func randomHex(nBytes int) string {
	b := make([]byte, nBytes)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

type statusCapture struct {
	http.ResponseWriter
	status int
}

func (sc *statusCapture) WriteHeader(code int) {
	sc.status = code
	sc.ResponseWriter.WriteHeader(code)
}

func (rt *Router) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	w.Header().Set("Access-Control-Allow-Origin", "*")
	w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Correlation-Id, traceparent")
	w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
	if r.Method == http.MethodOptions {
		w.WriteHeader(http.StatusNoContent)
		return
	}

	if r.URL.Path == "/health" {
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok","service":"api-gateway","lang":"go"}`))
		return
	}
	if r.URL.Path == "/metrics" {
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		_, _ = w.Write([]byte(rt.Metrics.RenderPrometheus()))
		return
	}

	rt.Metrics.RequestsTotal.Add(1)

	// [ÖĞREN] W3C Trace Context (traceparent) + Korelasyon Kimliği (NFR-11)
	corrID := r.Header.Get("X-Correlation-Id")
	if corrID == "" {
		corrID = uuid.NewString()
		r.Header.Set("X-Correlation-Id", corrID)
	}
	traceParent := r.Header.Get("traceparent")
	if traceParent == "" {
		traceParent = fmt.Sprintf("00-%s-%s-01", randomHex(16), randomHex(8))
		r.Header.Set("traceparent", traceParent)
	}
	w.Header().Set("X-Correlation-Id", corrID)
	w.Header().Set("traceparent", traceParent)

	// 1) JWT Kimlik Doğrulama & RBAC Yetkilendirme (Bölüm 15)
	actor := "anonymous"
	if rt.Verifier != nil && rt.Verifier.Enforced {
		claims, err := rt.Verifier.Verify(r.Header.Get("Authorization"), time.Now())
		if err != nil {
			rt.Metrics.AuthRejectedTotal.Add(1)
			http.Error(w, fmt.Sprintf(`{"error":"unauthorized","detail":"%s"}`, err.Error()), http.StatusUnauthorized)
			return
		}
		reqRole := RequiredRole(r.Method, r.URL.Path)
		if !HasRole(claims.RealmAccess.Roles, reqRole) {
			rt.Metrics.ForbiddenTotal.Add(1)
			http.Error(w, fmt.Sprintf(`{"error":"forbidden","requiredRole":"%s"}`, reqRole), http.StatusForbidden)
			return
		}
		actor = claims.Username
		if actor == "" {
			actor = claims.Sub
		}
		r.Header.Set("X-Kalkan-User", actor)
		r.Header.Set("X-Kalkan-Roles", strings.Join(claims.RealmAccess.Roles, ","))
	}

	// 2) Redis / Bellek Hız Sınırı (Rate Limiting -> HTTP 429)
	if rt.Limiter != nil {
		rlKey := actor
		if rlKey == "anonymous" {
			rlKey = strings.Split(r.RemoteAddr, ":")[0]
		}
		allowed, remaining, limit := rt.Limiter.Allow(r.Context(), rlKey)
		w.Header().Set("X-RateLimit-Limit", strconv.Itoa(limit))
		w.Header().Set("X-RateLimit-Remaining", strconv.Itoa(remaining))
		if !allowed {
			rt.Metrics.RateLimitedTotal.Add(1)
			http.Error(w, `{"error":"rate_limit_exceeded"}`, http.StatusTooManyRequests)
			return
		}
	}

	// 3) En uzun ön-ek eşleşmesiyle hedef mikroservise vekil yönlendirme
	var matched *RouteSpec
	for i := range rt.Routes {
		if strings.HasPrefix(r.URL.Path, rt.Routes[i].Prefix) {
			matched = &rt.Routes[i]
			break
		}
	}
	if matched == nil {
		http.Error(w, `{"error":"route_not_found"}`, http.StatusNotFound)
		return
	}

	sc := &statusCapture{ResponseWriter: w, status: http.StatusOK}
	matched.Proxy.ServeHTTP(sc, r)
	elapsedUs := uint64(time.Since(start).Microseconds())
	rt.Metrics.LatencyMicrosSum.Add(elapsedUs)

	log.Printf(
		`{"level":"INFO","service":"api-gateway","route":"%s","method":"%s","path":"%s","user":"%s","status":%d,"latency_us":%d,"correlation_id":"%s","traceparent":"%s"}`,
		matched.Name, r.Method, r.URL.Path, actor, sc.status, elapsedUs, corrID, traceParent,
	)
}
