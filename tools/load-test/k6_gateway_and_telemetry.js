// ==============================================================================
// KALKAN — k6 Yük Testi (Faz 12: Go api-gateway -> scenario-svc & telemetry-gateway)
// 20 sanal kullanıcı (VU) × 10 sn boyunca JWT + W3C traceparent ile yük uygular.
// Hedefler: p95 < 150 ms, hata oranı < %1.
// ==============================================================================
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  vus: 20,
  duration: "10s",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<150"],
  },
};

const GATEWAY_URL = __ENV.GATEWAY_URL || "http://kalkan-api-gateway:8080";
const AUTH_TOKEN = __ENV.AUTH_TOKEN || "";
const SCENARIO_ID = "10000000-0000-0000-0000-000000000001";

export default function () {
  const headers = {
    "Content-Type": "application/json",
    ...(AUTH_TOKEN ? { Authorization: `Bearer ${AUTH_TOKEN}` } : {}),
  };

  // 1) Gateway -> scenario-svc (Redis Cache-Aside GET)
  const r1 = http.get(`${GATEWAY_URL}/api/scenarios/${SCENARIO_ID}`, { headers });
  check(r1, {
    "scenario GET 200": (r) => r.status === 200,
    "has traceparent header": (r) => Boolean(r.headers["Traceparent"] || r.headers["traceparent"]),
    "has correlation header": (r) => Boolean(r.headers["X-Correlation-Id"] || r.headers["x-correlation-id"]),
  });

  // 2) Gateway -> telemetry-gateway (Redis GEO canlı birim listesi)
  const r2 = http.get(`${GATEWAY_URL}/api/telemetry/units?scenarioId=${SCENARIO_ID}`, { headers });
  check(r2, {
    "telemetry units GET 200": (r) => r.status === 200,
  });

  sleep(0.05);
}
