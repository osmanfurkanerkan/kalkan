# ==============================================================================
# KALKAN — anomaly-svc (Python 3.12 + Redis Kayan Pencere Jamming Anomali Servisi)
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

COPY services/anomaly-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY services/anomaly-svc/pyproject.toml ./services/anomaly-svc/pyproject.toml
COPY services/anomaly-svc/src ./services/anomaly-svc/src
COPY services/anomaly-svc/tests ./services/anomaly-svc/tests

RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/anomaly-svc/generated

WORKDIR /app/services/anomaly-svc
ENV PYTHONPATH="/app/services/anomaly-svc/src:/app/services/anomaly-svc/generated"
ENV PYTHONUNBUFFERED=1

EXPOSE 8005

CMD ["python", "-m", "anomaly_svc.main"]
