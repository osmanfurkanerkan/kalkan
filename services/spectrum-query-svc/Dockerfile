# ==============================================================================
# KALKAN — spectrum-query-svc (Java 21 / Spring Boot 3 Multi-Stage Dockerfile)
# [NEDEN] 1. aşama (builder) Gradle + JDK ile Protobuf derler ve JAR üretir;
#         2. aşama (runtime) yalnızca hafif JRE imajını kullanır (~150 MB tasarruf).
# ==============================================================================
FROM gradle:8.11-jdk21 AS builder

WORKDIR /workspace
COPY contracts/proto ./contracts/proto
COPY services/spectrum-query-svc ./services/spectrum-query-svc

WORKDIR /workspace/services/spectrum-query-svc
RUN gradle --no-daemon bootJar -x test

FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY --from=builder /workspace/services/spectrum-query-svc/build/libs/*.jar app.jar

EXPOSE 8082
# [NEDEN] Konteyner RAM sınırına saygılı JVM bellek ayarı (MaxRAMPercentage).
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75.0", "-jar", "/app/app.jar"]
