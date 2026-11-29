# ==============================================================================
# KALKAN — sensor-ingest (Python — Faz 1; Faz 7'de Rust ile kıyaslanacak)
# [NEDEN] Bağlam (build context) repo köküdür; böylece `contracts/proto`
#         dosyaları doğrudan derleme sırasında kopyalanıp taze kod üretilir.
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

# [NEDEN] Bağımlılıkları koddan önce kurarak Docker katman önbelleğinden yararlanıyoruz.
COPY services/sensor-ingest/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Sözleşmeleri ve servis kodunu kopyala
COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY services/sensor-ingest/pyproject.toml ./services/sensor-ingest/pyproject.toml
COPY services/sensor-ingest/src ./services/sensor-ingest/src
COPY services/sensor-ingest/tests ./services/sensor-ingest/tests

# Protobuf & gRPC Python kodlarını sözleşmelerden taze üret
RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/sensor-ingest/generated

WORKDIR /app/services/sensor-ingest
ENV PYTHONPATH="/app/services/sensor-ingest/src:/app/services/sensor-ingest/generated"
ENV PYTHONUNBUFFERED=1

EXPOSE 50051 8001

CMD ["python", "-m", "sensor_ingest.main"]
