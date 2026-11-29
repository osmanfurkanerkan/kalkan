# ==============================================================================
# KALKAN — signal-sim (Python Sentetik IQ Simülatörü — Faz 1)
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

COPY services/signal-sim/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY contracts/proto ./contracts/proto
COPY tools/proto/gen_python.sh ./tools/proto/gen_python.sh
COPY scenarios ./scenarios
COPY services/signal-sim/pyproject.toml ./services/signal-sim/pyproject.toml
COPY services/signal-sim/src ./services/signal-sim/src
COPY services/signal-sim/tests ./services/signal-sim/tests

RUN chmod +x ./tools/proto/gen_python.sh && \
    ./tools/proto/gen_python.sh services/signal-sim/generated

WORKDIR /app/services/signal-sim
ENV PYTHONPATH="/app/services/signal-sim/src:/app/services/signal-sim/generated"
ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "signal_sim.main", "--scenario", "/app/scenarios/faz1_demo.yaml"]
