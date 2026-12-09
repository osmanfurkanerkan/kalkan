# ==============================================================================
# KALKAN — sensor-ingest-rs (Rust 1.83 gRPC + MinIO Claim-Check + Kafka — Faz 7)
# ==============================================================================
FROM rust:1-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake make g++ pkg-config protobuf-compiler libprotobuf-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY contracts/proto ./contracts/proto
COPY services/sensor-ingest-rs ./services/sensor-ingest-rs

WORKDIR /workspace/services/sensor-ingest-rs
RUN cargo build --release --bin sensor-ingest-rs

FROM debian:bookworm-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /workspace/services/sensor-ingest-rs/target/release/sensor-ingest-rs /usr/local/bin/sensor-ingest-rs

EXPOSE 50051 8001
CMD ["/usr/local/bin/sensor-ingest-rs"]
