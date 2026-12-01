package com.kalkan.spectrumquery.api.dto;

import java.time.Instant;
import java.util.UUID;

public record FrameDto(
        UUID id,
        String sensorCode,
        Instant frameStart,
        int durationMs,
        double fStartHz,
        double fEndHz,
        String bucket,
        String objectKey
) {}
