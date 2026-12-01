#!/usr/bin/env bash
# ==============================================================================
# KALKAN — Python Protobuf & gRPC Kod Üreticisi
# [NEDEN] Tek doğru kaynak olan `contracts/proto/` dosyalarından her Python servisi
#         için güncel `*_pb2.py` ve `*_pb2_grpc.py` dosyalarını üretir.
# Kullanım: ./tools/proto/gen_python.sh services/sensor-ingest/generated
# ==============================================================================
set -euo pipefail

OUT_DIR="${1:?Kullanim: $0 <hedef_klasor>}"
PROTO_ROOT="contracts/proto"

mkdir -p "${OUT_DIR}"

python3 -m grpc_tools.protoc \
  -I "${PROTO_ROOT}" \
  --python_out="${OUT_DIR}" \
  --grpc_python_out="${OUT_DIR}" \
  "${PROTO_ROOT}/kalkan/common/v1/envelope.proto" \
  "${PROTO_ROOT}/kalkan/spectrum/v1/ingest.proto" \
  "${PROTO_ROOT}/kalkan/spectrum/v1/spectrum.proto" \
  "${PROTO_ROOT}/kalkan/spectrum/v1/classifier.proto" \
  "${PROTO_ROOT}/kalkan/ew/v1/jamming.proto"

# Python'un alt klasörleri paket olarak tanıması için __init__.py oluştur
for dir in \
  "${OUT_DIR}/kalkan" \
  "${OUT_DIR}/kalkan/common" \
  "${OUT_DIR}/kalkan/common/v1" \
  "${OUT_DIR}/kalkan/spectrum" \
  "${OUT_DIR}/kalkan/spectrum/v1" \
  "${OUT_DIR}/kalkan/ew" \
  "${OUT_DIR}/kalkan/ew/v1"; do
  mkdir -p "${dir}"
  touch "${dir}/__init__.py"
done

echo "OK: Python Protobuf/gRPC kodlari uretildi -> ${OUT_DIR}"
