package com.kalkan.spectrumquery.api.dto;

import java.time.Instant;
import java.util.UUID;

public record DetectionDto(
        UUID id,
        String sensorCode,
        UUID frameId,
        String label,
        Instant tStart,
        Instant tEnd,
        double fLowHz,
        double fHighHz,
        double confidence,
        String modelVersion,
        String modulation,
        Double modulationConfidence
) {}
