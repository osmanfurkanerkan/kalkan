# detector-svc

## Ne İş Yapar?
`spectrum.frames.v1` Kafka topic'inden gelen `SpectrogramFrameReady` olaylarını tüketir, MinIO'dan (`kalkan-spectrograms`) spektrogram PNG görüntüsünü okur ve **ONNX Runtime** üzerinde eğitilmiş **YOLO11n** (`yolo11n-v1`) modelini çalıştırarak sinyal ve jammer adaylarını (`signal`, `wideband_noise`, `sweep`, `burst`) tespit eder.

Tespit edilen piksel kutularını gerçek **UTC zaman** ve **Hz frekans** koordinatlarına dönüştürür (**FR-A07**), model sürüm bilgisini (`detector_model_version`, **FR-A11**) ekleyerek `spectrum.detections.v1` topic'ine yayınlar.

## Girdiler ve Çıktılar
- **Tükettiği Kafka Topic:** `spectrum.frames.v1` (`kalkan.spectrum.v1.SpectrogramFrameReady`, `EventEnvelope` içinde)
- **Okuduğu MinIO Bucket'ları:**
  - `kalkan-models` (başlangıçta `best.onnx` modelini indirir ve yerel diskte önbellekler)
  - `kalkan-spectrograms` (her karenin RGB PNG spektrogramı)
- **Ürettiği Kafka Topic:** `spectrum.detections.v1` (`kalkan.spectrum.v1.DetectionsPublished`, partition key = `sensor_id`)
- **HTTP Gözlemlenebilirlik (`:8003`):** `/health`, `/ready`, `/metrics` (Prometheus)

## Ortam Değişkenleri
| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `DETECTOR_HTTP_PORT` | `8003` | Health/Ready/Metrics HTTP portu |
| `DETECTOR_MODEL_VERSION` | `yolo11n-v1` | `DetectionsPublished` içine yazılan model sürümü (FR-A11) |
| `DETECTOR_MODEL_BUCKET` | `kalkan-models` | ONNX modelinin bulunduğu MinIO bucket'ı |
| `DETECTOR_MODEL_KEY` | `detector/yolo11n-v1/best.onnx` | ONNX model nesne anahtarı |
| `DETECTOR_MODEL_LOCAL_PATH` | `/tmp/kalkan-models/best.onnx` | İndirilen modelin yerel önbellek yolu |
| `DETECTOR_IMGSZ` | `320` | YOLO letterbox girdi boyutu |
| `DETECTOR_CONF_THRESH` | `0.25` | Minimum güven eşiği |
| `DETECTOR_IOU_THRESH` | `0.45` | Class-aware NMS IoU eşiği |
| `MINIO_ENDPOINT` | `http://localhost:9000` | MinIO S3 adresi |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASS` | `kalkan_minio` / `kalkan_minio_local_dev` | MinIO erişim bilgileri |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Kafka broker adresi |
| `KAFKA_GROUP_ID` | `detector-svc-v1` | Kafka tüketici grubu |

## Çalıştırma ve Test
```bash
# Birim testler ve kapsam kontrolü (>= %70)
make test-detector

# 5 servisli canlı uçtan uca akış (Faz 4 E2E)
make faz4-e2e
```
