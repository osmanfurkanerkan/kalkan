"""Faz 5 — Hafif RF/IQ Modülasyon Sınıflandırıcı (MLP) Eğitici ve ONNX Dışa Aktarıcı.

[NEDEN] Ağır PyTorch CNN eğitimi yerine 12 fiziksel RF/IQ özniteliği (4. derece
kümülantlar + anlık genlik/frekans + spektral düzlük) üzerinde 2 gizli katmanlı
kompakt bir MLP (~1.028 parametre) eğitip standart ONNX opset-17 grafına çeviriyoruz:
  - CPU üzerinde ~2 saniyede eğitilir (bilgisayarı ısıtmaz).
  - Model dosyası ~10 KB olur, ONNX Runtime ile < 0.3 ms'de çalışır (edge dostu).
  - Büyük RadioML 2018.01A GPU CNN eğitimine geçilmek istenirse gRPC sözleşmesi ve
    ONNX Runtime servis kabuğu tek satır değişmeden aynı kalır.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import time

import boto3
from botocore.config import Config
import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
import onnxruntime as ort

from classifier_svc.features import MODULATION_CLASSES, NUM_FEATURES, extract_rf_features
from signal_sim.scenario import SignalSpec
from signal_sim.waveforms import generate_awgn, synthesize_signal


def _channelize_baseband(
    iq: np.ndarray,
    sample_rate_hz: float,
    freq_offset_hz: float,
    bandwidth_hz: float,
) -> np.ndarray:
    """detector-svc'nin canlıda uyguladığı DDC + FFT alçak geçiren süzgecinin birebir aynısı."""
    n = len(iq)
    t = np.arange(n, dtype=np.float64) / sample_rate_hz
    shifted = iq.astype(np.complex128) * np.exp(-1j * 2.0 * np.pi * freq_offset_hz * t)
    spec = np.fft.fft(shifted)
    freqs = np.fft.fftfreq(n, d=1.0 / sample_rate_hz)
    cutoff = max(bandwidth_hz * 0.65, 6_000.0)
    filtered = np.fft.ifft(spec * (np.abs(freqs) <= cutoff))
    return filtered.astype(np.complex64)


def build_synthetic_dataset(
    samples_per_class: int = 500,
    n_iq_samples: int = 2048,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """4 modülasyon (BPSK, QPSK, 16QAM, FM) x SNR 0..20 dB için dengeli öznitelik veri seti üretir."""
    rng = np.random.default_rng(seed)
    fs = 250_000.0
    noise_floor = 0.02

    x_rows: list[np.ndarray] = []
    y_rows: list[int] = []
    snr_rows: list[float] = []

    kind_map = [("bpsk", 0), ("qpsk", 1), ("16qam", 2), ("fm", 3)]
    for kind, cls_id in kind_map:
        for _ in range(samples_per_class):
            snr_db = float(rng.uniform(0.0, 20.0))
            bw = float(rng.uniform(14_000.0, 48_000.0))
            f_off = float(rng.uniform(-75_000.0, 75_000.0))
            t0 = float(rng.uniform(0.0, 1.0))

            spec = SignalSpec(
                kind=kind,
                label="signal",
                modulation=kind.upper(),
                freq_offset_hz=f_off,
                bandwidth_hz=bw,
                snr_db=snr_db,
                start_sec=0.0,
                end_sec=1.0,
            )
            iq = generate_awgn(n_iq_samples, power=noise_floor, rng=rng)
            iq = iq + synthesize_signal(spec, n_iq_samples, fs, noise_floor, t0, rng)

            # Gerçekçi YOLO kutu sapması simülasyonu (+- %8 frekans/bant hatası)
            est_off = f_off + float(rng.uniform(-0.08 * bw, 0.08 * bw))
            est_bw = bw * float(rng.uniform(0.85, 1.25))
            bb = _channelize_baseband(iq, fs, est_off, est_bw)

            x_rows.append(extract_rf_features(bb))
            y_rows.append(cls_id)
            snr_rows.append(snr_db)

    x = np.stack(x_rows, axis=0).astype(np.float32)
    y = np.array(y_rows, dtype=np.int64)
    snrs = np.array(snr_rows, dtype=np.float32)

    perm = rng.permutation(len(y))
    return x[perm], y[perm], snrs[perm]


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=1, keepdims=True)


def train_mlp_numpy(
    x_train: np.ndarray,
    y_train: np.ndarray,
    hidden1: int = 32,
    hidden2: int = 16,
    epochs: int = 280,
    lr: float = 0.015,
    l2: float = 1e-4,
    seed: int = 42,
) -> dict[str, np.ndarray]:
    """Saf NumPy + Adam optimizer ile 2 gizli katmanlı MLP eğitir (GPU/PyTorch gerekmez)."""
    rng = np.random.default_rng(seed)
    mean = x_train.mean(axis=0).astype(np.float32)
    std = np.maximum(x_train.std(axis=0), 1e-5).astype(np.float32)
    xn = (x_train - mean) / std

    n_samples, d_in = xn.shape
    n_classes = len(MODULATION_CLASSES)

    params = {
        "W1": (rng.normal(0, np.sqrt(2.0 / d_in), (d_in, hidden1))).astype(np.float32),
        "b1": np.zeros(hidden1, dtype=np.float32),
        "W2": (rng.normal(0, np.sqrt(2.0 / hidden1), (hidden1, hidden2))).astype(np.float32),
        "b2": np.zeros(hidden2, dtype=np.float32),
        "W3": (rng.normal(0, np.sqrt(2.0 / hidden2), (hidden2, n_classes))).astype(np.float32),
        "b3": np.zeros(n_classes, dtype=np.float32),
    }

    m = {k: np.zeros_like(v) for k, v in params.items()}
    v = {k: np.zeros_like(v) for k, v in params.items()}
    y_onehot = np.eye(n_classes, dtype=np.float32)[y_train]

    for step in range(1, epochs + 1):
        # Forward
        z1 = xn @ params["W1"] + params["b1"]
        a1 = np.maximum(0.0, z1)
        z2 = a1 @ params["W2"] + params["b2"]
        a2 = np.maximum(0.0, z2)
        logits = a2 @ params["W3"] + params["b3"]
        probs = _softmax(logits)

        # Backward (cross-entropy + L2)
        dlogits = (probs - y_onehot) / n_samples
        grads = {
            "W3": a2.T @ dlogits + l2 * params["W3"],
            "b3": dlogits.sum(axis=0),
        }
        da2 = dlogits @ params["W3"].T
        dz2 = da2 * (z2 > 0)
        grads["W2"] = a1.T @ dz2 + l2 * params["W2"]
        grads["b2"] = dz2.sum(axis=0)

        da1 = dz2 @ params["W2"].T
        dz1 = da1 * (z1 > 0)
        grads["W1"] = xn.T @ dz1 + l2 * params["W1"]
        grads["b1"] = dz1.sum(axis=0)

        # Adam update
        b1_a, b2_a, eps = 0.9, 0.999, 1e-8
        for k in params:
            m[k] = b1_a * m[k] + (1.0 - b1_a) * grads[k]
            v[k] = b2_a * v[k] + (1.0 - b2_a) * (grads[k] ** 2)
            m_hat = m[k] / (1.0 - b1_a**step)
            v_hat = v[k] / (1.0 - b2_a**step)
            params[k] -= lr * m_hat / (np.sqrt(v_hat) + eps)

    params["mean"] = mean
    params["std"] = std
    return params


def export_mlp_to_onnx(params: dict[str, np.ndarray], out_path: Path) -> Path:
    """Standartlaştırma + 3 katmanlı MLP + Softmax grafını standart ONNX opset-17 olarak kaydeder."""
    inits = [
        numpy_helper.from_array(params["mean"], name="feat_mean"),
        numpy_helper.from_array(params["std"], name="feat_std"),
        numpy_helper.from_array(params["W1"], name="W1"),
        numpy_helper.from_array(params["b1"], name="b1"),
        numpy_helper.from_array(params["W2"], name="W2"),
        numpy_helper.from_array(params["b2"], name="b2"),
        numpy_helper.from_array(params["W3"], name="W3"),
        numpy_helper.from_array(params["b3"], name="b3"),
    ]

    nodes = [
        helper.make_node("Sub", ["features", "feat_mean"], ["x_centered"]),
        helper.make_node("Div", ["x_centered", "feat_std"], ["x_norm"]),
        helper.make_node("Gemm", ["x_norm", "W1", "b1"], ["z1"]),
        helper.make_node("Relu", ["z1"], ["a1"]),
        helper.make_node("Gemm", ["a1", "W2", "b2"], ["z2"]),
        helper.make_node("Relu", ["z2"], ["a2"]),
        helper.make_node("Gemm", ["a2", "W3", "b3"], ["logits"]),
        helper.make_node("Softmax", ["logits"], ["probs"], axis=1),
    ]

    graph = helper.make_graph(
        nodes=nodes,
        name="kalkan_modulation_classifier_v1",
        inputs=[helper.make_tensor_value_info("features", TensorProto.FLOAT, ["batch", NUM_FEATURES])],
        outputs=[helper.make_tensor_value_info("probs", TensorProto.FLOAT, ["batch", len(MODULATION_CLASSES)])],
        initializer=inits,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 9
    onnx.checker.check_model(model)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(out_path))
    return out_path


def evaluate_onnx_classifier(
    onnx_path: Path,
    x_test: np.ndarray,
    y_test: np.ndarray,
    snr_test: np.ndarray,
) -> dict:
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name

    latencies_ms: list[float] = []
    preds = np.zeros(len(y_test), dtype=np.int64)
    for i in range(len(y_test)):
        t0 = time.perf_counter()
        probs = session.run(None, {input_name: x_test[i : i + 1]})[0][0]
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        preds[i] = int(np.argmax(probs))

    overall_acc = float(np.mean(preds == y_test))
    per_class_acc = {
        cls: round(float(np.mean(preds[y_test == cid] == cid)), 4)
        for cid, cls in enumerate(MODULATION_CLASSES)
    }

    snr_buckets = [("0-5dB", 0.0, 5.0), ("6-12dB", 5.0, 12.0), ("13-20dB", 12.0, 21.0)]
    per_snr_acc: dict[str, float] = {}
    for label, lo, hi in snr_buckets:
        mask = (snr_test >= lo) & (snr_test < hi)
        if np.any(mask):
            per_snr_acc[label] = round(float(np.mean(preds[mask] == y_test[mask])), 4)

    lat_arr = np.array(latencies_ms)
    return {
        "test_samples": int(len(y_test)),
        "model_size_kb": round(onnx_path.stat().st_size / 1024.0, 2),
        "overall_accuracy": round(overall_acc, 4),
        "per_class_accuracy": per_class_acc,
        "per_snr_accuracy": per_snr_acc,
        "onnx_inference_ms": {
            "mean": round(float(np.mean(lat_arr)), 4),
            "p95": round(float(np.percentile(lat_arr, 95)), 4),
        },
    }


def upload_to_minio(local_path: Path, model_version: str) -> str:
    client = boto3.client(
        "s3",
        endpoint_url="http://minio:9000",
        aws_access_key_id="kalkan_minio",
        aws_secret_access_key="kalkan_minio_local_dev",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )
    key = f"classifier/{model_version}/model.onnx"
    client.put_object(
        Bucket="kalkan-models",
        Key=key,
        Body=local_path.read_bytes(),
        ContentType="application/octet-stream",
    )
    return f"s3://kalkan-models/{key}"


def main() -> None:
    parser = argparse.ArgumentParser(description="KALKAN hafif RF modülasyon sınıflandırıcı (ONNX) eğitici")
    parser.add_argument("--samples-per-class", type=int, default=600)
    parser.add_argument("--out-dir", default="ml/artifacts/modcls-v1")
    parser.add_argument("--model-version", default="modcls-v1")
    parser.add_argument("--upload-minio", action="store_true")
    args = parser.parse_args()

    t_start = time.perf_counter()
    x, y, snrs = build_synthetic_dataset(samples_per_class=args.samples_per_class, seed=42)
    split = int(0.8 * len(y))
    x_train, y_train = x[:split], y[:split]
    x_test, y_test, snr_test = x[split:], y[split:], snrs[split:]

    params = train_mlp_numpy(x_train, y_train)
    out_dir = Path(args.out_dir)
    onnx_path = export_mlp_to_onnx(params, out_dir / "model.onnx")
    report = evaluate_onnx_classifier(onnx_path, x_test, y_test, snr_test)
    report["train_total_sec"] = round(time.perf_counter() - t_start, 2)
    report["model_version"] = args.model_version

    if args.upload_minio:
        report["minio_uri"] = upload_to_minio(onnx_path, args.model_version)

    (out_dir / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
