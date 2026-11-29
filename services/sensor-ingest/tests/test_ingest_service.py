"""IngestService (Claim-Check garantisi), Protobuf zarflama ve gRPC akış testleri."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import urllib.error
import urllib.request

from google.protobuf.timestamp_pb2 import Timestamp
import grpc
import pytest

from kalkan.common.v1 import envelope_pb2
from kalkan.spectrum.v1 import ingest_pb2, ingest_pb2_grpc
from sensor_ingest.config import Settings
from sensor_ingest.domain import IqBlock, IqChunk
from sensor_ingest.grpc_server import create_grpc_server
from sensor_ingest.kafka_publisher import build_iq_block_envelope
from sensor_ingest.main import JsonFormatter
from sensor_ingest.metrics import IngestMetrics, start_observability_server
from sensor_ingest.service import IngestService


class FakeObjectStore:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.call_order: list[str] = []
        self.objects: dict[tuple[str, str], bytes] = {}

    def put_bytes(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        self.call_order.append("minio_put")
        if self.fail:
            raise RuntimeError("MinIO baglanti hatasi (simule)")
        self.objects[(bucket, key)] = data


class FakeEventPublisher:
    def __init__(self, shared_order: list[str]) -> None:
        self.call_order = shared_order
        self.published: list[tuple[IqBlock, str, str]] = []

    def publish_iq_block_stored(
        self,
        block: IqBlock,
        bucket: str,
        correlation_id: str,
    ) -> None:
        self.call_order.append("kafka_publish")
        self.published.append((block, bucket, correlation_id))


def _chunk(samples: int, seq: int = 0) -> IqChunk:
    return IqChunk(
        sensor_id="S1",
        session_id="sess-test",
        sequence_number=seq,
        captured_at=datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc),
        center_freq_hz=433_000_000.0,
        sample_rate_hz=2_000_000.0,
        iq_bytes=b"\xaa" * (samples * 8),
        sample_count=samples,
    )


def test_claim_check_writes_minio_before_publishing_kafka() -> None:
    store = FakeObjectStore()
    pub = FakeEventPublisher(shared_order=store.call_order)
    metrics = IngestMetrics()
    svc = IngestService(
        store=store,
        publisher=pub,
        bucket="kalkan-iq",
        block_samples=100,
        metrics=metrics,
    )

    summary = svc.ingest_stream([_chunk(100, 0), _chunk(50, 1)], correlation_id="corr-123")

    assert summary.sensor_id == "S1"
    assert summary.blocks_stored == 2
    assert summary.total_samples == 150
    assert len(store.objects) == 2
    assert len(pub.published) == 2
    # [DİKKAT] Her blok için önce MinIO, hemen ardından Kafka çağrılmalıdır
    assert store.call_order == ["minio_put", "kafka_publish", "minio_put", "kafka_publish"]
    assert pub.published[0][2] == "corr-123"


def test_minio_failure_never_publishes_to_kafka() -> None:
    """Bölüm 7.1.2 kuralı: MinIO'ya yazma başarılı olmadan Kafka olayı ASLA basılmaz."""
    store = FakeObjectStore(fail=True)
    pub = FakeEventPublisher(shared_order=store.call_order)
    metrics = IngestMetrics()
    svc = IngestService(
        store=store,
        publisher=pub,
        bucket="kalkan-iq",
        block_samples=100,
        metrics=metrics,
    )

    with pytest.raises(RuntimeError, match="MinIO baglanti hatasi"):
        svc.ingest_stream([_chunk(100, 0)], correlation_id="corr-fail")

    assert len(pub.published) == 0
    assert store.call_order == ["minio_put"]
    assert metrics.errors_total.labels(stage="minio_put")._value.get() == 1.0


def test_protobuf_event_envelope_round_trip() -> None:
    block = IqBlock(
        block_id="blk-1",
        sensor_id="S2",
        session_id="sess-9",
        start_ts=datetime(2026, 11, 29, 10, 5, 0, tzinfo=timezone.utc),
        duration_ms=33,
        center_freq_hz=433_500_000.0,
        sample_rate_hz=2_000_000.0,
        sample_count=65536,
        payload_bytes=b"\x00" * 16,
        object_key="sensors/S2/sess-9/blk-1.cf32",
    )

    env = build_iq_block_envelope(block=block, bucket="kalkan-iq", correlation_id="corr-xyz")
    raw = env.SerializeToString()

    decoded_env = envelope_pb2.EventEnvelope()
    decoded_env.ParseFromString(raw)
    assert decoded_env.event_type == "spectrum.iq.blocks.v1"
    assert decoded_env.schema_version == 1
    assert decoded_env.producer == "sensor-ingest"
    assert decoded_env.correlation_id == "corr-xyz"

    decoded_payload = ingest_pb2.IqBlockStored()
    decoded_payload.ParseFromString(decoded_env.payload)
    assert decoded_payload.sensor_id == "S2"
    assert decoded_payload.bucket == "kalkan-iq"
    assert decoded_payload.object_key == "sensors/S2/sess-9/blk-1.cf32"
    assert decoded_payload.sample_count == 65536


def test_grpc_stream_iq_end_to_end_in_process() -> None:
    store = FakeObjectStore()
    pub = FakeEventPublisher(shared_order=store.call_order)
    svc = IngestService(store=store, publisher=pub, bucket="kalkan-iq", block_samples=128)

    # Port 0 -> işletim sistemi boş bir port atar (paralel testlerde çakışma olmaz)
    server = create_grpc_server(ingest_service=svc, port=0)
    bound_port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    try:
        with grpc.insecure_channel(f"127.0.0.1:{bound_port}") as channel:
            stub = ingest_pb2_grpc.SensorIngestServiceStub(channel)

            def req_gen():
                ts = Timestamp()
                ts.FromDatetime(datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc))
                for i in range(3):
                    yield ingest_pb2.StreamIqRequest(
                        sensor_id="S3",
                        session_id="sess-grpc",
                        sequence_number=i,
                        captured_at=ts,
                        center_freq_hz=434_000_000.0,
                        sample_rate_hz=2_000_000.0,
                        iq_samples_cf32=b"\x01" * (64 * 8),
                        sample_count=64,
                    )

            resp = stub.StreamIq(req_gen(), metadata=[("x-correlation-id", "corr-grpc-1")])
            # 3 * 64 = 192 örnek -> 1 tam blok (128) + 1 flush blok (64) = 2 blok
            assert resp.sensor_id == "S3"
            assert resp.blocks_stored == 2
            assert resp.total_samples == 192
            assert len(store.objects) == 2
            assert pub.published[0][2] == "corr-grpc-1"
    finally:
        server.stop(grace=1)


def test_observability_endpoints_health_ready_and_metrics() -> None:
    metrics = IngestMetrics()
    metrics.blocks_stored_total.labels(sensor_id="S1").inc()
    ready_flag = {"ok": False}
    http_srv = start_observability_server(
        port=0, metrics=metrics, is_ready_fn=lambda: ready_flag["ok"]
    )
    port = http_srv.server_address[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
            assert r.status == 200
        with pytest.raises(urllib.error.HTTPError) as exc_503:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/ready")
        assert exc_503.value.code == 503

        ready_flag["ok"] = True
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ready") as r:
            assert r.status == 200
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics") as r:
            body = r.read().decode("utf-8")
            assert "kalkan_ingest_blocks_stored_total" in body
        with pytest.raises(urllib.error.HTTPError) as exc_404:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/nonexistent")
        assert exc_404.value.code == 404
    finally:
        http_srv.shutdown()


def test_kafka_publish_failure_increments_error_metric() -> None:
    class FailingPublisher:
        def publish_iq_block_stored(self, block: IqBlock, bucket: str, correlation_id: str) -> None:
            raise RuntimeError("Kafka broker erisilemiyor")

    store = FakeObjectStore()
    metrics = IngestMetrics()
    svc = IngestService(
        store=store,
        publisher=FailingPublisher(),
        bucket="kalkan-iq",
        block_samples=100,
        metrics=metrics,
    )

    with pytest.raises(RuntimeError, match="Kafka broker erisilemiyor"):
        svc.ingest_stream([_chunk(100, 0)], correlation_id="corr-kafka-err")

    assert len(store.objects) == 1
    assert metrics.errors_total.labels(stage="kafka_publish")._value.get() == 1.0


def test_grpc_invalid_payload_returns_invalid_argument() -> None:
    store = FakeObjectStore()
    pub = FakeEventPublisher(shared_order=store.call_order)
    svc = IngestService(store=store, publisher=pub, bucket="kalkan-iq", block_samples=128)
    server = create_grpc_server(ingest_service=svc, port=0)
    bound_port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    try:
        with grpc.insecure_channel(f"127.0.0.1:{bound_port}") as channel:
            stub = ingest_pb2_grpc.SensorIngestServiceStub(channel)

            def bad_gen():
                yield ingest_pb2.StreamIqRequest(
                    sensor_id="S1",
                    session_id="sess-bad",
                    sample_rate_hz=2_000_000.0,
                    iq_samples_cf32=b"\x00\x01",  # 10 örnek için 80 byte olmalıydı
                    sample_count=10,
                )

            with pytest.raises(grpc.RpcError) as exc_info:
                stub.StreamIq(bad_gen())
            assert exc_info.value.code() == grpc.StatusCode.INVALID_ARGUMENT
    finally:
        server.stop(grace=1)


def test_settings_from_env_and_json_log_formatter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INGEST_GRPC_PORT", "55051")
    monkeypatch.setenv("INGEST_BLOCK_SAMPLES", "32768")
    monkeypatch.setenv("MINIO_BUCKET_IQ", "custom-iq")
    cfg = Settings.from_env()
    assert cfg.grpc_port == 55051
    assert cfg.block_samples == 32768
    assert cfg.minio_bucket == "custom-iq"

    formatter = JsonFormatter()
    rec = logging.LogRecord("sensor_ingest", logging.INFO, __file__, 1, "test mesaji", (), None)
    rec.correlation_id = "corr-log-1"
    rec.sensor_id = "S1"
    parsed = json.loads(formatter.format(rec))
    assert parsed["service"] == "sensor-ingest"
    assert parsed["correlation_id"] == "corr-log-1"
    assert parsed["sensor_id"] == "S1"
    assert parsed["msg"] == "test mesaji"
