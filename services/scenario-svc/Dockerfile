# ==============================================================================
# KALKAN — scenario-svc (Java 21 / Spring Boot 3 + PostGIS + TimescaleDB — Faz 8)
# ==============================================================================
FROM gradle:8.11-jdk21 AS builder

WORKDIR /workspace
COPY contracts/proto ./contracts/proto
COPY services/scenario-svc ./services/scenario-svc

WORKDIR /workspace/services/scenario-svc
RUN gradle --no-daemon bootJar -x test

FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY --from=builder /workspace/services/scenario-svc/build/libs/*.jar app.jar

EXPOSE 8085
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75.0", "-jar", "/app/app.jar"]
