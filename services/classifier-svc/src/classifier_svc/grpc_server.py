"""gRPC ModulationClassifierService sunucusu."""

from __future__ import annotations

from concurrent import futures
import logging
import time

import grpc

from classifier_svc.metrics import ClassifierMetrics
from classifier_svc.onnx_classifier import ClassifierEnginePort
from kalkan.spectrum.v1 import classifier_pb2, classifier_pb2_grpc

logger = logging.getLogger("classifier_svc")


class ModulationClassifierServicer(classifier_pb2_grpc.ModulationClassifierServiceServicer):
    def __init__(self, engine: ClassifierEnginePort, metrics: ClassifierMetrics | None = None) -> None:
        self._engine = engine
        self._metrics = metrics or ClassifierMetrics()

    def Classify(  # noqa: N802
        self,
        request: classifier_pb2.ClassifyRequest,
        context: grpc.ServicerContext,
    ) -> classifier_pb2.ClassifyResponse:
        t0 = time.perf_counter()
        if not request.iq_cf32:
            self._metrics.requests_total.labels(modulation="none", status="invalid_argument").inc()
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "iq_cf32 bos olamaz")

        try:
            result = self._engine.classify_iq_bytes(request.iq_cf32)
        except ValueError as exc:
            self._metrics.requests_total.labels(modulation="none", status="invalid_argument").inc()
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except Exception as exc:
            self._metrics.requests_total.labels(modulation="none", status="internal_error").inc()
            logger.exception("Modülasyon sınıflandırma hatası")
            context.abort(grpc.StatusCode.INTERNAL, f"Siniflandirma hatasi: {exc}")

        self._metrics.inference_seconds.observe(time.perf_counter() - t0)
        self._metrics.requests_total.labels(modulation=result.modulation, status="ok").inc()

        return classifier_pb2.ClassifyResponse(
            modulation=result.modulation,
            confidence=result.confidence,
            model_version=result.model_version,
            class_scores=result.class_scores,
        )


def build_grpc_server(
    engine: ClassifierEnginePort,
    metrics: ClassifierMetrics,
    port: int,
) -> tuple[grpc.Server, int]:
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    classifier_pb2_grpc.add_ModulationClassifierServiceServicer_to_server(
        ModulationClassifierServicer(engine=engine, metrics=metrics),
        server,
    )
    bound_port = server.add_insecure_port(f"0.0.0.0:{port}")
    return server, bound_port
