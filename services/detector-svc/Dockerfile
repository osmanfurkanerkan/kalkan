# ==============================================================================
# KALKAN — detector-svc (Python 3.12 + ONNX Runtime YOLO11n Tespit Servisi — Faz 4)
# [NEDEN] Eğitimdeki ağır PyTorch yerine yalnızca hafif onnxruntime (~60 MB)
#         kullanılır; böylece üretim imajı küçük kalır ve uç cihazlara (edge) uyar.
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

COPY services/detector-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY services/detector-svc/pyproject.toml ./services/detector-svc/pyproject.toml
COPY services/detector-svc/src ./services/detector-svc/src
COPY services/detector-svc/tests ./services/detector-svc/tests

RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/detector-svc/generated

WORKDIR /app/services/detector-svc
ENV PYTHONPATH="/app/services/detector-svc/src:/app/services/detector-svc/generated"
ENV PYTHONUNBUFFERED=1

EXPOSE 8003

CMD ["python", "-m", "detector_svc.main"]
