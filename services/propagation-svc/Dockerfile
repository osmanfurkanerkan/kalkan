FROM python:3.12-slim

WORKDIR /app
COPY services/propagation-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/propagation-svc/pyproject.toml ./pyproject.toml
COPY services/propagation-svc/src ./src
RUN pip install --no-cache-dir --no-deps .

EXPOSE 8006
CMD ["uvicorn", "propagation_svc.app:app", "--host", "0.0.0.0", "--port", "8006"]
