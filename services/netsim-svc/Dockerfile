FROM python:3.12-slim

WORKDIR /app
COPY services/netsim-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/netsim-svc/pyproject.toml ./pyproject.toml
COPY services/netsim-svc/src ./src
RUN pip install --no-cache-dir --no-deps .

EXPOSE 8008
CMD ["uvicorn", "netsim_svc.app:app", "--host", "0.0.0.0", "--port", "8008"]
