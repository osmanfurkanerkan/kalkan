FROM golang:1.23-alpine AS builder
WORKDIR /app

COPY services/api-gateway/go.mod ./
COPY services/api-gateway/ ./
RUN go mod tidy && CGO_ENABLED=0 GOOS=linux go build -o /api-gateway ./cmd/gateway

FROM alpine:3.20 AS runtime
RUN apk add --no-cache ca-certificates
COPY --from=builder /api-gateway /usr/local/bin/api-gateway

EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/api-gateway"]
