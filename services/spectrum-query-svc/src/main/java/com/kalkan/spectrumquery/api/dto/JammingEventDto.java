package com.kalkan.spectrumquery.api.dto;

import java.time.Instant;
import java.util.UUID;

public record JammingEventDto(
        UUID id,
        String sensorCode,
        String kind,
        double fLowHz,
        double fHighHz,
        double score,
        double excessPowerDb,
        Instant firstSeen,
        Instant clearedAt
) {}
