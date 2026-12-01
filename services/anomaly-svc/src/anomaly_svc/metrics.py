"""Prometheus metrikleri ve /health, /ready, /metrics HTTP sunucusu (NFR-10)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, generate_latest


class AnomalyMetrics:
    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.frames_processed_total = Counter(
            "kalkan_anomaly_frames_processed_total",
            "Islenen DetectionsPublished olay sayisi",
            ["sensor_id"],
            registry=self.registry,
        )
        self.jamming_detected_total = Counter(
            "kalkan_anomaly_jamming_detected_total",
            "Uretilen ew.jamming.detected.v1 olay sayisi",
            ["sensor_id", "band_bucket"],
            registry=self.registry,
        )
        self.jamming_cleared_total = Counter(
            "kalkan_anomaly_jamming_cleared_total",
            "Uretilen ew.jamming.cleared.v1 olay sayisi",
            ["sensor_id", "band_bucket"],
            registry=self.registry,
        )
        self.errors_total = Counter(
            "kalkan_anomaly_errors_total",
            "Anomali isleme hatalari",
            ["stage"],
            registry=self.registry,
        )
        self.active_anomalies = Gauge(
            "kalkan_anomaly_active_zones",
            "Aktif jamming bolgesi sayisi",
            registry=self.registry,
        )


def start_observability_server(port: int, metrics: AnomalyMetrics, is_ready_fn) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send(200, b'{"status":"ok"}', "application/json")
            elif self.path == "/ready":
                if is_ready_fn():
                    self._send(200, b'{"status":"ready"}', "application/json")
                else:
                    self._send(503, b'{"status":"not_ready"}', "application/json")
            elif self.path == "/metrics":
                self._send(200, generate_latest(metrics.registry), CONTENT_TYPE_LATEST)
            else:
                self._send(404, b'{"error":"not_found"}', "application/json")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=server.serve_forever, name="anomaly-http-obs", daemon=True).start()
    return server
