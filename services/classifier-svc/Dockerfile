# ==============================================================================
# KALKAN — classifier-svc (Python 3.12 + gRPC + ONNX Runtime Modülasyon Sınıflandırıcı)
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

COPY services/classifier-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY services/classifier-svc/pyproject.toml ./services/classifier-svc/pyproject.toml
COPY services/classifier-svc/src ./services/classifier-svc/src
COPY services/classifier-svc/tests ./services/classifier-svc/tests

RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/classifier-svc/generated

WORKDIR /app/services/classifier-svc
ENV PYTHONPATH="/app/services/classifier-svc/src:/app/services/classifier-svc/generated"
ENV PYTHONUNBUFFERED=1

EXPOSE 50052 8004

CMD ["python", "-m", "classifier_svc.main"]
