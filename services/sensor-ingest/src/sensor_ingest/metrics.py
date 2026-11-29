"""Prometheus metrikleri ve /health, /ready, /metrics HTTP sunucusu (NFR-10)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest


class IngestMetrics:
    """[NEDEN] Her servis kendi RED metriklerini (Rate, Errors, Duration) ve iş metriklerini
    sunar; Faz 7'de Python vs Rust hız kıyaslamasında bu metrikler temel alınır.
    """

    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.blocks_stored_total = Counter(
            "kalkan_ingest_blocks_stored_total",
            "MinIO'ya yazilip Kafka'ya yayinlanan toplam IQ blogu sayisi",
            ["sensor_id"],
            registry=self.registry,
        )
        self.samples_ingested_total = Counter(
            "kalkan_ingest_samples_total",
            "Alinan toplam IQ ornegi sayisi",
            ["sensor_id"],
            registry=self.registry,
        )
        self.bytes_stored_total = Counter(
            "kalkan_ingest_bytes_stored_total",
            "MinIO'ya yazilan toplam ham IQ byte sayisi",
            ["sensor_id"],
            registry=self.registry,
        )
        self.errors_total = Counter(
            "kalkan_ingest_errors_total",
            "Ingest sirasinda olusan hata sayisi",
            ["stage"],
            registry=self.registry,
        )
        self.block_persist_seconds = Histogram(
            "kalkan_ingest_block_persist_seconds",
            "Tek bir IQ blogunun MinIO + Kafka yazma suresi (saniye)",
            buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
            registry=self.registry,
        )


def start_observability_server(port: int, metrics: IngestMetrics, is_ready_fn) -> ThreadingHTTPServer:
    """Arka planda /health, /ready ve /metrics uç noktalarını sunan hafif HTTP sunucusu."""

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
                data = generate_latest(metrics.registry)
                self._send(200, data, CONTENT_TYPE_LATEST)
            else:
                self._send(404, b'{"error":"not_found"}', "application/json")

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return  # Varsayılan stderr HTTP log gürültüsünü kapat

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    thread = threading.Thread(target=server.serve_forever, name="http-observability", daemon=True)
    thread.start()
    return server
