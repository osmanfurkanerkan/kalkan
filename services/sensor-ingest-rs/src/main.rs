//! sensor-ingest-rs giriş noktası: tonic gRPC StreamIq -> MinIO Claim-Check -> Kafka spectrum.iq.blocks.v1.

use std::env;
use std::net::SocketAddr;
use std::sync::{
    atomic::{AtomicBool, AtomicU64, Ordering},
    Arc,
};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use axum::{http::StatusCode, routing::get, Router};
use prost::Message;
use prost_types::Timestamp;
use rdkafka::config::ClientConfig;
use rdkafka::producer::{FutureProducer, FutureRecord};
use tonic::{transport::Server, Request, Response, Status, Streaming};
use uuid::Uuid;

use sensor_ingest_rs::accumulator::{BlockAccumulator, IqBlock};
use sensor_ingest_rs::proto::common_v1::EventEnvelope;
use sensor_ingest_rs::proto::spectrum_v1::sensor_ingest_service_server::{
    SensorIngestService, SensorIngestServiceServer,
};
use sensor_ingest_rs::proto::spectrum_v1::{IqBlockStored, StreamIqRequest, StreamIqResponse};
use sensor_ingest_rs::s3::MinioWriter;

struct Metrics {
    blocks_stored: AtomicU64,
    samples_ingested: AtomicU64,
    errors: AtomicU64,
    ready: AtomicBool,
}

impl Metrics {
    fn new() -> Self {
        Self {
            blocks_stored: AtomicU64::new(0),
            samples_ingested: AtomicU64::new(0),
            errors: AtomicU64::new(0),
            ready: AtomicBool::new(false),
        }
    }

    fn render(&self) -> String {
        let blocks = self.blocks_stored.load(Ordering::Relaxed);
        let samples = self.samples_ingested.load(Ordering::Relaxed);
        let errs = self.errors.load(Ordering::Relaxed);
        format!(
            "# HELP kalkan_ingest_blocks_stored_total Rust sensor-ingest-rs ile MinIO+Kafka'ya yazilan blok sayisi\n\
             # TYPE kalkan_ingest_blocks_stored_total counter\n\
             kalkan_ingest_blocks_stored_total {blocks}\n\
             # HELP kalkan_ingest_samples_total Islenen toplam IQ ornek sayisi\n\
             # TYPE kalkan_ingest_samples_total counter\n\
             kalkan_ingest_samples_total {samples}\n\
             # HELP kalkan_ingest_errors_total Hata sayisi\n\
             # TYPE kalkan_ingest_errors_total counter\n\
             kalkan_ingest_errors_total {errs}\n"
        )
    }
}

struct IngestGrpcServer {
    s3: MinioWriter,
    producer: FutureProducer,
    iq_bucket: String,
    topic_out: String,
    block_samples: usize,
    metrics: Arc<Metrics>,
}

fn now_proto_ts() -> Timestamp {
    let dur = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
    Timestamp {
        seconds: dur.as_secs() as i64,
        nanos: dur.subsec_nanos() as i32,
    }
}

impl IngestGrpcServer {
    async fn persist_and_publish(&self, block: IqBlock, correlation_id: &str) -> Result<(), Status> {
        // [DİKKAT] Claim-Check garantisi: Önce MinIO'ya yazılır; başarısızsa Kafka'ya ASLA olay basılmaz!
        if let Err(e) = self
            .s3
            .put_bytes(
                &self.iq_bucket,
                &block.object_key,
                &block.payload_bytes,
                "application/octet-stream",
            )
            .await
        {
            self.metrics.errors.fetch_add(1, Ordering::Relaxed);
            return Err(Status::unavailable(format!("MinIO yazma hatasi: {e}")));
        }

        let payload = IqBlockStored {
            sensor_id: block.sensor_id.clone(),
            session_id: block.session_id.clone(),
            block_id: block.block_id.clone(),
            start_ts: block.start_ts.or_else(|| Some(now_proto_ts())),
            duration_ms: block.duration_ms,
            center_freq_hz: block.center_freq_hz,
            sample_rate_hz: block.sample_rate_hz,
            sample_count: block.sample_count,
            bucket: self.iq_bucket.clone(),
            object_key: block.object_key.clone(),
            byte_size: block.payload_bytes.len() as u64,
        };

        let env = EventEnvelope {
            event_id: Uuid::new_v4().to_string(),
            event_type: "spectrum.iq.blocks.v1".to_string(),
            schema_version: 1,
            occurred_at: Some(now_proto_ts()),
            producer: "sensor-ingest-rs".to_string(),
            correlation_id: correlation_id.to_string(),
            causation_id: String::new(),
            payload: payload.encode_to_vec(),
        };

        let encoded = env.encode_to_vec();
        let record = FutureRecord::to(&self.topic_out)
            .key(&block.sensor_id)
            .payload(&encoded);

        if let Err((e, _)) = self.producer.send(record, Duration::from_secs(10)).await {
            self.metrics.errors.fetch_add(1, Ordering::Relaxed);
            return Err(Status::unavailable(format!("Kafka yayin hatasi: {e}")));
        }

        self.metrics.blocks_stored.fetch_add(1, Ordering::Relaxed);
        Ok(())
    }
}

#[tonic::async_trait]
impl SensorIngestService for IngestGrpcServer {
    async fn stream_iq(
        &self,
        request: Request<Streaming<StreamIqRequest>>,
    ) -> Result<Response<StreamIqResponse>, Status> {
        let mut stream = request.into_inner();
        let correlation_id = Uuid::new_v4().to_string();

        let mut acc: Option<BlockAccumulator> = None;
        let mut sensor_id = String::new();
        let mut session_id = String::new();
        let mut blocks_stored: u64 = 0;
        let mut total_samples: u64 = 0;

        while let Some(chunk) = stream.message().await? {
            if chunk.sensor_id.is_empty() || chunk.sample_rate_hz <= 0.0 {
                return Err(Status::invalid_argument("sensor_id veya sample_rate_hz gecersiz"));
            }

            if acc.is_none() {
                sensor_id = chunk.sensor_id.clone();
                session_id = if chunk.session_id.is_empty() {
                    Uuid::new_v4().to_string()
                } else {
                    chunk.session_id.clone()
                };
                acc = Some(BlockAccumulator::new(
                    sensor_id.clone(),
                    session_id.clone(),
                    chunk.center_freq_hz,
                    chunk.sample_rate_hz,
                    self.block_samples,
                ));
            }

            let samples_in_chunk = (chunk.iq_samples_cf32.len() / 8) as u64;
            total_samples += samples_in_chunk;
            self.metrics.samples_ingested.fetch_add(samples_in_chunk, Ordering::Relaxed);

            let ready = acc
                .as_mut()
                .unwrap()
                .push(&chunk.iq_samples_cf32, chunk.captured_at)
                .map_err(Status::invalid_argument)?;

            for block in ready {
                self.persist_and_publish(block, &correlation_id).await?;
                blocks_stored += 1;
            }
        }

        if let Some(ref mut a) = acc {
            if let Some(tail) = a.flush() {
                self.persist_and_publish(tail, &correlation_id).await?;
                blocks_stored += 1;
            }
        }

        Ok(Response::new(StreamIqResponse {
            sensor_id,
            session_id,
            blocks_stored,
            total_samples,
        }))
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_string())
}

#[tokio::main]
async fn main() {
    let grpc_port: u16 = env_or("INGEST_GRPC_PORT", "50051").parse().unwrap_or(50051);
    let http_port: u16 = env_or("INGEST_HTTP_PORT", "8001").parse().unwrap_or(8001);
    let block_samples: usize = env_or("INGEST_BLOCK_SAMPLES", "65536").parse().unwrap_or(65536);

    let minio_endpoint = env_or("MINIO_ENDPOINT", "http://localhost:9000");
    let minio_user = env_or("MINIO_ROOT_USER", "kalkan_minio");
    let minio_pass = env_or("MINIO_ROOT_PASS", "kalkan_minio_local_dev");
    let iq_bucket = env_or("MINIO_BUCKET_IQ", "kalkan-iq");

    let kafka_brokers = env_or("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092");
    let topic_out = env_or("KAFKA_TOPIC_IQ_BLOCKS", "spectrum.iq.blocks.v1");

    let metrics = Arc::new(Metrics::new());

    // HTTP /health, /ready, /metrics sunucusu
    let m_health = Arc::clone(&metrics);
    let m_metrics = Arc::clone(&metrics);
    let app = Router::new()
        .route("/health", get(|| async { r#"{"status":"ok","impl":"rust"}"# }))
        .route(
            "/ready",
            get(move || {
                let m = Arc::clone(&m_health);
                async move {
                    if m.ready.load(Ordering::Relaxed) {
                        (StatusCode::OK, r#"{"status":"ready"}"#)
                    } else {
                        (StatusCode::SERVICE_UNAVAILABLE, r#"{"status":"not_ready"}"#)
                    }
                }
            }),
        )
        .route(
            "/metrics",
            get(move || {
                let m = Arc::clone(&m_metrics);
                async move { m.render() }
            }),
        );

    let http_listener = tokio::net::TcpListener::bind(("0.0.0.0", http_port))
        .await
        .expect("HTTP portu acilamadi");
    tokio::spawn(async move {
        let _ = axum::serve(http_listener, app).await;
    });

    let producer: FutureProducer = ClientConfig::new()
        .set("bootstrap.servers", &kafka_brokers)
        .set("acks", "all")
        .set("enable.idempotence", "true")
        .set("client.id", "kalkan-sensor-ingest-rs")
        .create()
        .expect("Kafka producer olusturulamadi");

    let svc = IngestGrpcServer {
        s3: MinioWriter::new(minio_endpoint, minio_user, minio_pass),
        producer,
        iq_bucket,
        topic_out,
        block_samples,
        metrics: Arc::clone(&metrics),
    };

    let addr: SocketAddr = ([0, 0, 0, 0], grpc_port).into();
    metrics.ready.store(true, Ordering::Relaxed);
    eprintln!(
        r#"{{"level":"INFO","service":"sensor-ingest-rs","msg":"baslatildi (grpc=:{grpc_port}, http=:{http_port})"}}"#
    );

    Server::builder()
        .add_service(
            SensorIngestServiceServer::new(svc)
                .max_decoding_message_size(32 * 1024 * 1024),
        )
        .serve(addr)
        .await
        .expect("gRPC sunucusu hatasi");
}
