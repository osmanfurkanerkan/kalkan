package gateway

import (
	"net/http"
	"net/http/httptest"
	"net/url"
	"testing"
	"time"
)

func testToken(t *testing.T, secret []byte, username string, roles []string, expOffset time.Duration) string {
	t.Helper()
	var c Claims
	c.Sub = "user-" + username
	c.Username = username
	c.Exp = time.Now().Add(expOffset).Unix()
	c.RealmAccess.Roles = roles
	tok, err := SignHS256(c, secret)
	if err != nil {
		t.Fatalf("sign jwt: %v", err)
	}
	return "Bearer " + tok
}

func TestGatewayRBACTracingAndRateLimit(t *testing.T) {
	var seenCorr, seenTrace, seenUser string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		seenCorr = r.Header.Get("X-Correlation-Id")
		seenTrace = r.Header.Get("traceparent")
		seenUser = r.Header.Get("X-Kalkan-User")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"ok":true}`))
	}))
	defer upstream.Close()

	u, _ := url.Parse(upstream.URL)
	secret := []byte("unit-test-hmac-key-only")
	router := NewRouter(
		[]RouteSpec{
			{Name: "scenarios", Prefix: "/api/scenarios", Target: u},
			{Name: "plans", Prefix: "/api/plans", Target: u},
		},
		&JWTVerifier{Secret: secret, Enforced: true},
		NewMemoryRateLimiter(3, time.Minute),
	)

	// 1) Token olmadan -> 401 Unauthorized
	rec1 := httptest.NewRecorder()
	router.ServeHTTP(rec1, httptest.NewRequest(http.MethodGet, "/api/scenarios", nil))
	if rec1.Code != http.StatusUnauthorized {
		t.Fatalf("expected 401 without token, got %d", rec1.Code)
	}

	// 2) viewer rolü GET /api/scenarios -> 200 OK + traceparent & correlationId
	viewerTok := testToken(t, secret, "viewer-demo", []string{"viewer"}, time.Hour)
	req2 := httptest.NewRequest(http.MethodGet, "/api/scenarios", nil)
	req2.Header.Set("Authorization", viewerTok)
	rec2 := httptest.NewRecorder()
	router.ServeHTTP(rec2, req2)
	if rec2.Code != http.StatusOK {
		t.Fatalf("expected 200 for viewer GET, got %d", rec2.Code)
	}
	if seenCorr == "" || seenTrace == "" || seenUser != "viewer-demo" {
		t.Fatalf("expected trace/user headers propagated, got corr=%q trace=%q user=%q", seenCorr, seenTrace, seenUser)
	}

	// 3) viewer rolü POST /api/plans/123/approve -> 403 Forbidden (operator gerekir!)
	req3 := httptest.NewRequest(http.MethodPost, "/api/plans/123/approve", nil)
	req3.Header.Set("Authorization", viewerTok)
	rec3 := httptest.NewRecorder()
	router.ServeHTTP(rec3, req3)
	if rec3.Code != http.StatusForbidden {
		t.Fatalf("expected 403 for viewer approve, got %d", rec3.Code)
	}

	// 4) operator rolü POST /api/plans/123/approve -> 200 OK
	opTok := testToken(t, secret, "osman-operator", []string{"operator"}, time.Hour)
	for i := 0; i < 3; i++ {
		req := httptest.NewRequest(http.MethodPost, "/api/plans/123/approve", nil)
		req.Header.Set("Authorization", opTok)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		if rec.Code != http.StatusOK {
			t.Fatalf("expected 200 for operator request #%d, got %d", i+1, rec.Code)
		}
	}

	// 5) 4. istek (limit=3/dk) -> 429 Too Many Requests!
	req4 := httptest.NewRequest(http.MethodPost, "/api/plans/123/approve", nil)
	req4.Header.Set("Authorization", opTok)
	rec4 := httptest.NewRecorder()
	router.ServeHTTP(rec4, req4)
	if rec4.Code != http.StatusTooManyRequests {
		t.Fatalf("expected 429 after rate limit, got %d", rec4.Code)
	}
}
