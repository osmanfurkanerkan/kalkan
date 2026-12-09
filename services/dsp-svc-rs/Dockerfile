# ==============================================================================
# KALKAN — dsp-svc-rs (Rust 1.83 STFT/FFT Spektrogram Servisi — Faz 7)
# [NEDEN] Çok aşamalı (multi-stage) derleme ile yalnızca ~30 MB'lık hafif
#         Debian slim imajı ve sıfır GC duraklamalı yerel makine kodu üretilir.
# ==============================================================================
FROM rust:1-slim-bookworm AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    cmake make g++ pkg-config protobuf-compiler libprotobuf-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
COPY contracts/proto ./contracts/proto
COPY services/dsp-svc-rs ./services/dsp-svc-rs

WORKDIR /workspace/services/dsp-svc-rs
RUN cargo build --release --bins

FROM debian:bookworm-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /workspace/services/dsp-svc-rs/target/release/dsp-svc-rs /usr/local/bin/dsp-svc-rs
COPY --from=builder /workspace/services/dsp-svc-rs/target/release/dsp_bench /usr/local/bin/dsp_bench

EXPOSE 8002
CMD ["/usr/local/bin/dsp-svc-rs"]
