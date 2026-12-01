"""ONNX Runtime tabanlı modülasyon sınıflandırıcı motoru."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort

from classifier_svc.features import MODULATION_CLASSES, decode_iq_cf32, extract_rf_features


@dataclass(frozen=True)
class ClassificationResult:
    modulation: str
    confidence: float
    model_version: str
    class_scores: dict[str, float]


class ClassifierEnginePort(Protocol):
    model_version: str

    def classify_iq_bytes(self, iq_bytes: bytes) -> ClassificationResult: ...


class OnnxModulationClassifier:
    """12 RF özniteliğini çıkarıp ONNX MLP modelinde milisaniye altında sınıflandırır."""

    def __init__(self, model_path: str | Path, model_version: str = "modcls-v1") -> None:
        self.model_version = model_version
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_name = self._session.get_inputs()[0].name

    def classify_iq_bytes(self, iq_bytes: bytes) -> ClassificationResult:
        iq = decode_iq_cf32(iq_bytes)
        feats = extract_rf_features(iq).reshape(1, -1)
        probs = self._session.run(None, {self._input_name: feats})[0][0]
        return _probs_to_result(probs, self.model_version)


def _probs_to_result(probs: np.ndarray, model_version: str) -> ClassificationResult:
    best_idx = int(np.argmax(probs))
    scores = {cls: float(probs[i]) for i, cls in enumerate(MODULATION_CLASSES)}
    return ClassificationResult(
        modulation=MODULATION_CLASSES[best_idx],
        confidence=float(probs[best_idx]),
        model_version=model_version,
        class_scores=scores,
    )
