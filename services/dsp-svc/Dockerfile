# ==============================================================================
# KALKAN — dsp-svc (Python 3.12 STFT/FFT Spektrogram Servisi — Faz 3)
# Faz 7'de Rust ile yeniden yazılıp NFR-03 (>= 3x hızlanma) kıyaslaması yapılacak.
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

COPY services/dsp-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY services/dsp-svc/pyproject.toml ./services/dsp-svc/pyproject.toml
COPY services/dsp-svc/src ./services/dsp-svc/src
COPY services/dsp-svc/tests ./services/dsp-svc/tests

RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/dsp-svc/generated

WORKDIR /app/services/dsp-svc
ENV PYTHONPATH="/app/services/dsp-svc/src:/app/services/dsp-svc/generated"
ENV PYTHONUNBUFFERED=1

EXPOSE 8002

CMD ["python", "-m", "dsp_svc.main"]
