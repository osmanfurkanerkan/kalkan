FROM python:3.12-slim

WORKDIR /app
COPY services/optimizer-svc/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/optimizer-svc/pyproject.toml ./pyproject.toml
COPY services/optimizer-svc/src ./src
RUN pip install --no-cache-dir --no-deps .

EXPOSE 8007
CMD ["uvicorn", "optimizer_svc.app:app", "--host", "0.0.0.0", "--port", "8007"]
