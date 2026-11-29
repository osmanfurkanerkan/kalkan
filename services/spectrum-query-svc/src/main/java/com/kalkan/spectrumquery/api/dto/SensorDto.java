package com.kalkan.spectrumquery.api.dto;

import java.util.UUID;

/**
 * [ÖĞREN] Java 21 `record`: Sadece veri taşıyan değişmez (immutable) sınıfları
 * getter/equals/hashCode şablon kodu olmadan tek satırda tanımlamamızı sağlar.
 */
public record SensorDto(
        UUID id,
        String code,
        String kind,
        double centerFreqHz,
        double sampleRateHz,
        double bandwidthHz,
        String status,
        double siteLat,
        double siteLon
) {}
