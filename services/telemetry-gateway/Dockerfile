# ==============================================================================
# KALKAN — telemetry-gateway (Go 1.23 — Goroutine + Redis GEO + Kafka Batch)
# ==============================================================================
FROM golang:1.23-alpine AS builder
WORKDIR /app

COPY services/telemetry-gateway/go.mod ./
COPY services/telemetry-gateway/ ./
RUN go mod tidy && CGO_ENABLED=0 GOOS=linux go build -o /telemetry-gateway ./cmd/gateway

FROM alpine:3.20 AS runtime
RUN apk add --no-cache ca-certificates
COPY --from=builder /telemetry-gateway /usr/local/bin/telemetry-gateway

EXPOSE 8084
ENTRYPOINT ["/usr/local/bin/telemetry-gateway"]
