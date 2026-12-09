FROM python:3.12-slim

WORKDIR /app
COPY services/unit-sim/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/unit-sim/pyproject.toml ./pyproject.toml
COPY services/unit-sim/src ./src
RUN pip install --no-cache-dir --no-deps .

ENTRYPOINT ["python", "-m", "unit_sim.main"]
