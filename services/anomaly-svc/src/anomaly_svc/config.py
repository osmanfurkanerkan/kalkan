"""anomaly-svc ortam değişkeni yapılandırması (12-Factor App)."""

from __future__ import annotations

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class AnomalyRulesConfig:
    """Jamming tetikleme ve temizleme histerezis kuralları (FR-A09, FR-A10, NFR-05)."""

    window_size: int = 4
    trigger_hits: int = 2
    clear_clean_frames: int = 3
    min_jammer_confidence: float = 0.45
    # Tek seferlik kısa burst parazitleri yanlış alarm üretmesin diye burst eşiği daha katıdır.
    burst_trigger_hits: int = 4
    state_ttl_sec: int = 300


@dataclass(frozen=True)
class Settings:
    http_port: int = 8005
    log_level: str = "INFO"

    redis_url: str = "redis://localhost:6379/0"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_group_id: str = "anomaly-svc-v1"
    kafka_topic_detections: str = "spectrum.detections.v1"
    kafka_topic_jamming_detected: str = "ew.jamming.detected.v1"
    kafka_topic_jamming_cleared: str = "ew.jamming.cleared.v1"

    rules: AnomalyRulesConfig = AnomalyRulesConfig()

    @classmethod
    def from_env(cls) -> "Settings":
        rules = AnomalyRulesConfig(
            window_size=int(os.getenv("ANOMALY_WINDOW_SIZE", "4")),
            trigger_hits=int(os.getenv("ANOMALY_TRIGGER_HITS", "2")),
            clear_clean_frames=int(os.getenv("ANOMALY_CLEAR_CLEAN_FRAMES", "3")),
            min_jammer_confidence=float(os.getenv("ANOMALY_MIN_CONFIDENCE", "0.45")),
            burst_trigger_hits=int(os.getenv("ANOMALY_BURST_TRIGGER_HITS", "4")),
            state_ttl_sec=int(os.getenv("ANOMALY_STATE_TTL_SEC", "300")),
        )
        return cls(
            http_port=int(os.getenv("ANOMALY_HTTP_PORT", "8005")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            kafka_bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
            kafka_group_id=os.getenv("KAFKA_GROUP_ID", "anomaly-svc-v1"),
            kafka_topic_detections=os.getenv("KAFKA_TOPIC_DETECTIONS", "spectrum.detections.v1"),
            kafka_topic_jamming_detected=os.getenv("KAFKA_TOPIC_JAMMING_DETECTED", "ew.jamming.detected.v1"),
            kafka_topic_jamming_cleared=os.getenv("KAFKA_TOPIC_JAMMING_CLEARED", "ew.jamming.cleared.v1"),
            rules=rules,
        )
