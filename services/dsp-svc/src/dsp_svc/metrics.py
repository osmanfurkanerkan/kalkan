"""Prometheus metrikleri ve /health, /ready, /metrics HTTP sunucusu (NFR-10)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest


class DspMetrics:
    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.frames_produced_total = Counter(
            "kalkan_dsp_frames_produced_total",
            "Uretilip MinIO'ya yazilan ve Kafka'ya yayinlanan spektrogram sayisi",
            ["sensor_id"],
            registry=self.registry,
        )
        self.errors_total = Counter(
            "kalkan_dsp_errors_total",
            "DSP isleme sirasinda olusan hata sayisi",
            ["stage"],
            registry=self.registry,
        )
        self.compute_seconds = Histogram(
            "kalkan_dsp_stft_compute_seconds",
            "Saf STFT + PNG uretim suresi (saniye) — Faz 7 Rust kiyaslamasi icin",
            buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
            registry=self.registry,
        )
        self.e2e_block_seconds = Histogram(
            "kalkan_dsp_block_e2e_seconds",
            "MinIO oku + STFT + MinIO yaz + Kafka yayin toplam suresi (saniye)",
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
            registry=self.registry,
        )


def start_observability_server(port: int, metrics: DspMetrics, is_ready_fn) -> ThreadingHTTPServer:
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
    threading.Thread(target=server.serve_forever, name="dsp-http-obs", daemon=True).start()
    return server
