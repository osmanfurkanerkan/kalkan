FROM gradle:8.11-jdk21 AS builder
WORKDIR /workspace

COPY contracts ./contracts
COPY services/mission-orchestrator ./services/mission-orchestrator

WORKDIR /workspace/services/mission-orchestrator
RUN gradle --no-daemon bootJar -x test

FROM eclipse-temurin:21-jre-alpine
WORKDIR /app
COPY --from=builder /workspace/services/mission-orchestrator/build/libs/*.jar app.jar

EXPOSE 8086
ENTRYPOINT ["java", "-XX:+UseContainerSupport", "-XX:MaxRAMPercentage=70.0", "-jar", "/app/app.jar"]
