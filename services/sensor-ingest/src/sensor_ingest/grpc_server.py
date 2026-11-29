"""gRPC sunucusu: kalkan.spectrum.v1.SensorIngestService."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent import futures
from datetime import datetime, timezone
import logging
import uuid

import grpc

from kalkan.spectrum.v1 import ingest_pb2, ingest_pb2_grpc
from sensor_ingest.domain import IqChunk
from sensor_ingest.service import IngestService

logger = logging.getLogger("sensor_ingest")

# [NEDEN] Varsayılan gRPC mesaj sınırı 4 MB'tır; yüksek örnekleme hızlı IQ parçaları
#         için 32 MB üst sınırı tanıyoruz.
MAX_GRPC_MESSAGE_BYTES = 32 * 1024 * 1024


def _extract_correlation_id(context: grpc.ServicerContext) -> str:
    """FR-C03: gRPC metadata içinde x-correlation-id varsa alır, yoksa yeni UUID üretir."""
    metadata = dict(context.invocation_metadata() or [])
    return str(metadata.get("x-correlation-id") or uuid.uuid4())


def _iter_chunks(request_iterator: Iterator[ingest_pb2.StreamIqRequest]) -> Iterator[IqChunk]:
    for req in request_iterator:
        if req.HasField("captured_at"):
            captured_at = req.captured_at.ToDatetime(tzinfo=timezone.utc)
        else:
            captured_at = datetime.now(timezone.utc)
        yield IqChunk(
            sensor_id=req.sensor_id,
            session_id=req.session_id,
            sequence_number=req.sequence_number,
            captured_at=captured_at,
            center_freq_hz=req.center_freq_hz,
            sample_rate_hz=req.sample_rate_hz,
            iq_bytes=req.iq_samples_cf32,
            sample_count=req.sample_count,
        )


class SensorIngestServicer(ingest_pb2_grpc.SensorIngestServiceServicer):
    """Protobuf sözleşmesindeki `StreamIq` istemci akışını karşılar."""

    def __init__(self, ingest_service: IngestService) -> None:
        self._service = ingest_service

    def StreamIq(  # noqa: N802
        self,
        request_iterator: Iterator[ingest_pb2.StreamIqRequest],
        context: grpc.ServicerContext,
    ) -> ingest_pb2.StreamIqResponse:
        correlation_id = _extract_correlation_id(context)
        try:
            summary = self._service.ingest_stream(
                chunks=_iter_chunks(request_iterator),
                correlation_id=correlation_id,
            )
            logger.info(
                "IQ akisi tamamlandi",
                extra={
                    "correlation_id": correlation_id,
                    "sensor_id": summary.sensor_id,
                    "blocks_stored": summary.blocks_stored,
                    "total_samples": summary.total_samples,
                },
            )
            return ingest_pb2.StreamIqResponse(
                sensor_id=summary.sensor_id,
                session_id=summary.session_id,
                blocks_stored=summary.blocks_stored,
                total_samples=summary.total_samples,
            )
        except ValueError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except Exception as exc:  # pragma: no cover - beklenmeyen altyapı hatası
            context.abort(grpc.StatusCode.INTERNAL, f"Ingest hatasi: {exc}")


def create_grpc_server(ingest_service: IngestService, port: int, max_workers: int = 8) -> grpc.Server:
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=max_workers),
        options=[
            ("grpc.max_receive_message_length", MAX_GRPC_MESSAGE_BYTES),
            ("grpc.max_send_message_length", MAX_GRPC_MESSAGE_BYTES),
        ],
    )
    ingest_pb2_grpc.add_SensorIngestServiceServicer_to_server(
        SensorIngestServicer(ingest_service), server
    )
    server.add_insecure_port(f"0.0.0.0:{port}")
    return server
