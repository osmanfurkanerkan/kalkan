//! dsp-svc-rs giriş noktası: Kafka manuel commit -> MinIO IQ oku -> Rust STFT PNG -> MinIO yaz -> Kafka yayın.

use std::env;
use std::sync::{
    atomic::{AtomicBool, AtomicU64, Ordering},
    Arc,
};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use axum::{http::StatusCode, routing::get, Router};
use prost::Message;
use prost_types::Timestamp;
use rdkafka::config::ClientConfig;
use rdkafka::consumer::{CommitMode, Consumer, StreamConsumer};
use rdkafka::message::Message as KafkaMessage;
use rdkafka::producer::{FutureProducer, FutureRecord};
use uuid::Uuid;

use dsp_svc_rs::proto::{common_v1::EventEnvelope, spectrum_v1::{IqBlockStored, SpectrogramFrameReady}};
use dsp_svc_rs::s3::MinioClient;
use dsp_svc_rs::stft::{StftConfig, StftEngine};

struct Metrics {
    frames_produced: AtomicU64,
    errors: AtomicU64,
    compute_us_total: AtomicU64,
    ready: AtomicBool,
}

impl Metrics {
    fn new() -> Self {
        Self {
            frames_produced: AtomicU64::new(0),
            errors: AtomicU64::new(0),
            compute_us_total: AtomicU64::new(0),
            ready: AtomicBool::new(false),
        }
    }

    fn render(&self) -> String {
        let frames = self.frames_produced.load(Ordering::Relaxed);
        let errs = self.errors.load(Ordering::Relaxed);
        let sec_sum = self.compute_us_total.load(Ordering::Relaxed) as f64 / 1_000_000.0;
        format!(
            "# HELP kalkan_dsp_frames_produced_total Rust dsp-svc-rs tarafindan uretilen spektrogram sayisi\n\
             # TYPE kalkan_dsp_frames_produced_total counter\n\
             kalkan_dsp_frames_produced_total {frames}\n\
             # HELP kalkan_dsp_errors_total DSP isleme hata sayisi\n\
             # TYPE kalkan_dsp_errors_total counter\n\
             kalkan_dsp_errors_total {errs}\n\
             # HELP kalkan_dsp_stft_compute_seconds_sum Toplam saf Rust STFT+PNG suresi (saniye)\n\
             # TYPE kalkan_dsp_stft_compute_seconds_sum counter\n\
             kalkan_dsp_stft_compute_seconds_sum {sec_sum:.6}\n\
             # HELP kalkan_dsp_stft_compute_seconds_count Islenen blok sayisi\n\
             # TYPE kalkan_dsp_stft_compute_seconds_count counter\n\
             kalkan_dsp_stft_compute_seconds_count {frames}\n"
        )
    }
}

fn now_proto_ts() -> Timestamp {
    let dur = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
    Timestamp {
        seconds: dur.as_secs() as i64,
        nanos: dur.subsec_nanos() as i32,
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_string())
}

#[tokio::main]
async fn main() {
    let http_port: u16 = env_or("DSP_HTTP_PORT", "8002").parse().unwrap_or(8002);
    let minio_endpoint = env_or("MINIO_ENDPOINT", "http://localhost:9000");
    let minio_user = env_or("MINIO_ROOT_USER", "kalkan_minio");
    let minio_pass = env_or("MINIO_ROOT_PASS", "kalkan_minio_local_dev");
    let spec_bucket = env_or("MINIO_BUCKET_SPECTROGRAMS", "kalkan-spectrograms");

    let kafka_brokers = env_or("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092");
    let kafka_group = env_or("KAFKA_GROUP_ID", "dsp-svc");
    let topic_in = env_or("KAFKA_TOPIC_IQ_BLOCKS", "spectrum.iq.blocks.v1");
    let topic_out = env_or("KAFKA_TOPIC_FRAMES", "spectrum.frames.v1");

    let engine = Arc::new(StftEngine::new(StftConfig::default()).expect("STFT config gecerli"));
    let s3 = MinioClient::new(minio_endpoint, minio_user, minio_pass);
    let metrics = Arc::new(Metrics::new());

    // HTTP /health, /ready, /metrics sunucusu (NFR-10)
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

    let listener = tokio::net::TcpListener::bind(("0.0.0.0", http_port))
        .await
        .expect("HTTP portu acilamadi");
    tokio::spawn(async move {
        let _ = axum::serve(listener, app).await;
    });

    let producer: FutureProducer = ClientConfig::new()
        .set("bootstrap.servers", &kafka_brokers)
        .set("acks", "all")
        .set("enable.idempotence", "true")
        .set("client.id", "kalkan-dsp-svc-rs")
        .create()
        .expect("Kafka producer olusturulamadi");

    let consumer: StreamConsumer = ClientConfig::new()
        .set("bootstrap.servers", &kafka_brokers)
        .set("group.id", &kafka_group)
        .set("auto.offset.reset", "earliest")
        // [DİKKAT] Manuel offset commit: MinIO PNG + Kafka yayını bitmeden offset ilerlemez.
        .set("enable.auto.commit", "false")
        .create()
        .expect("Kafka consumer olusturulamadi");

    consumer
        .subscribe(&[topic_in.as_str()])
        .expect("Kafka topic aboneligi basarisiz");

    metrics.ready.store(true, Ordering::Relaxed);
    eprintln!(
        r#"{{"level":"INFO","service":"dsp-svc-rs","msg":"baslatildi ({topic_in} -> {topic_out}, port={http_port})"}}"#
    );

    loop {
        match consumer.recv().await {
            Err(err) => {
                metrics.errors.fetch_add(1, Ordering::Relaxed);
                eprintln!(r#"{{"level":"ERROR","service":"dsp-svc-rs","msg":"Kafka tuketici hatasi: {err}"}}"#);
                tokio::time::sleep(Duration::from_millis(250)).await;
            }
            Ok(msg) => {
                let Some(raw) = msg.payload() else {
                    let _ = consumer.commit_message(&msg, CommitMode::Sync);
                    continue;
                };

                let env = match EventEnvelope::decode(raw) {
                    Ok(e) if e.event_type == "spectrum.iq.blocks.v1" => e,
                    _ => {
                        metrics.errors.fetch_add(1, Ordering::Relaxed);
                        let _ = consumer.commit_message(&msg, CommitMode::Sync);
                        continue;
                    }
                };

                let block = match IqBlockStored::decode(env.payload.as_slice()) {
                    Ok(b) => b,
                    Err(_) => {
                        metrics.errors.fetch_add(1, Ordering::Relaxed);
                        let _ = consumer.commit_message(&msg, CommitMode::Sync);
                        continue;
                    }
                };

                let iq_bytes = match s3.get_bytes(&block.bucket, &block.object_key).await {
                    Ok(b) => b,
                    Err(e) => {
                        metrics.errors.fetch_add(1, Ordering::Relaxed);
                        eprintln!(r#"{{"level":"ERROR","service":"dsp-svc-rs","msg":"{e}"}}"#);
                        continue;
                    }
                };

                let t0 = Instant::now();
                let eng = Arc::clone(&engine);
                let png_res = tokio::task::spawn_blocking(move || eng.iq_bytes_to_png(&iq_bytes))
                    .await
                    .unwrap_or_else(|e| Err(format!("spawn_blocking: {e}")));

                let png_bytes = match png_res {
                    Ok(p) => p,
                    Err(e) => {
                        metrics.errors.fetch_add(1, Ordering::Relaxed);
                        eprintln!(r#"{{"level":"ERROR","service":"dsp-svc-rs","msg":"STFT hatasi: {e}"}}"#);
                        let _ = consumer.commit_message(&msg, CommitMode::Sync);
                        continue;
                    }
                };
                metrics
                    .compute_us_total
                    .fetch_add(t0.elapsed().as_micros() as u64, Ordering::Relaxed);

                let frame_id = Uuid::new_v4().to_string();
                let object_key = format!("frames/{}/{}/{}.png", block.sensor_id, block.session_id, frame_id);

                // [DİKKAT] Claim-Check sırası: Önce PNG MinIO'ya yazılır, başarısızsa Kafka yayını yapılmaz!
                if let Err(e) = s3.put_bytes(&spec_bucket, &object_key, &png_bytes, "image/png").await {
                    metrics.errors.fetch_add(1, Ordering::Relaxed);
                    eprintln!(r#"{{"level":"ERROR","service":"dsp-svc-rs","msg":"{e}"}}"#);
                    continue;
                }

                let half_bw = block.sample_rate_hz / 2.0;
                let cfg = engine.config();
                let frame_msg = SpectrogramFrameReady {
                    frame_id: frame_id.clone(),
                    sensor_id: block.sensor_id.clone(),
                    session_id: block.session_id.clone(),
                    source_block_id: block.block_id.clone(),
                    frame_start: block.start_ts.or_else(|| Some(now_proto_ts())),
                    duration_ms: block.duration_ms.max(1),
                    f_start_hz: block.center_freq_hz - half_bw,
                    f_end_hz: block.center_freq_hz + half_bw,
                    fft_size: cfg.fft_size as u32,
                    hop_size: cfg.hop_size as u32,
                    image_width_px: cfg.image_width as u32,
                    image_height_px: cfg.image_height as u32,
                    bucket: spec_bucket.clone(),
                    object_key,
                };

                let out_env = EventEnvelope {
                    event_id: Uuid::new_v4().to_string(),
                    event_type: "spectrum.frames.v1".to_string(),
                    schema_version: 1,
                    occurred_at: Some(now_proto_ts()),
                    producer: "dsp-svc-rs".to_string(),
                    correlation_id: if env.correlation_id.is_empty() {
                        env.event_id.clone()
                    } else {
                        env.correlation_id.clone()
                    },
                    causation_id: env.event_id.clone(),
                    payload: frame_msg.encode_to_vec(),
                };

                let encoded = out_env.encode_to_vec();
                let record = FutureRecord::to(&topic_out)
                    .key(&block.sensor_id)
                    .payload(&encoded);

                if let Err((e, _)) = producer.send(record, Duration::from_secs(10)).await {
                    metrics.errors.fetch_add(1, Ordering::Relaxed);
                    eprintln!(r#"{{"level":"ERROR","service":"dsp-svc-rs","msg":"Kafka yayin hatasi: {e}"}}"#);
                    continue;
                }

                let _ = consumer.commit_message(&msg, CommitMode::Sync);
                metrics.frames_produced.fetch_add(1, Ordering::Relaxed);
            }
        }
    }
}
