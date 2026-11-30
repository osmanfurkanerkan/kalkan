# ==============================================================================
# KALKAN — ML Veri Seti, YOLO11n Eğitimi ve ONNX Değerlendirme Ortamı (Faz 4)
# [NEDEN] Eğitim için ağır PyTorch/Ultralytics bağımlılıklarını üretim servisi
#         `detector-svc` konteynerinden tamamen ayırıyoruz (ADR-007).
# ==============================================================================
FROM python:3.12-slim

WORKDIR /app

# Ultralytics/OpenCV headless sistem kütüphaneleri
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 && \
    rm -rf /var/lib/apt/lists/*

# CPU PyTorch + ML bağımlılıkları
RUN pip install --no-cache-dir torch==2.5.1 torchvision==0.20.1
COPY ml/requirements.txt ./ml/requirements.txt
RUN pip install --no-cache-dir -r ml/requirements.txt

# Mevcut signal-sim ve dsp-svc modüllerini yeniden kullanıyoruz (sıfır train/serve kayması!)
COPY services/signal-sim/src ./services/signal-sim/src
COPY services/dsp-svc/src ./services/dsp-svc/src
COPY ml ./ml

ENV PYTHONPATH="/app/ml:/app/services/signal-sim/src:/app/services/dsp-svc/src"
ENV PYTHONUNBUFFERED=1
ENV YOLO_CONFIG_DIR="/tmp/ultralytics"

WORKDIR /app
