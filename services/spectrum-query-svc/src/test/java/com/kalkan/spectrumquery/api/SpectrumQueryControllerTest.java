package com.kalkan.spectrumquery.api;

import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kalkan.spectrumquery.api.dto.DetectionDto;
import com.kalkan.spectrumquery.api.dto.JammingEventDto;
import com.kalkan.spectrumquery.api.dto.SensorDto;
import com.kalkan.spectrumquery.application.SpectrumRepository;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(SpectrumQueryController.class)
class SpectrumQueryControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockitoBean
    private SpectrumRepository repository;

    @Test
    void returnsSensorsList() throws Exception {
        when(repository.findAllSensors()).thenReturn(List.of(
                new SensorDto(UUID.randomUUID(), "S1", "simulated", 433e6, 250e3, 250e3, "active", 39.93, 32.85)
        ));

        mockMvc.perform(get("/api/sensors"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].code").value("S1"))
                .andExpect(jsonPath("$[0].status").value("active"));
    }

    @Test
    void returnsFilteredDetectionsAndRejectsInvertedTimeRange() throws Exception {
        Instant from = Instant.parse("2026-11-29T10:00:00Z");
        Instant to = Instant.parse("2026-11-29T11:00:00Z");

        when(repository.findDetections(eq("S1"), eq(from), eq(to), eq("signal")))
                .thenReturn(List.of(new DetectionDto(
                        UUID.randomUUID(), "S1", UUID.randomUUID(), "signal",
                        from, from.plusSeconds(2), 432.9e6, 433.0e6, 0.91, "yolo11n-v1", "QPSK", 0.87
                )));

        mockMvc.perform(get("/api/sensors/S1/detections")
                        .param("from", from.toString())
                        .param("to", to.toString())
                        .param("label", "signal"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].label").value("signal"))
                .andExpect(jsonPath("$[0].modulation").value("QPSK"));

        // Bitiş başlangıçtan önce ise HTTP 400 dönmeli
        mockMvc.perform(get("/api/sensors/S1/detections")
                        .param("from", to.toString())
                        .param("to", from.toString()))
                .andExpect(status().isBadRequest());
    }

    @Test
    void returnsActiveJammingEvents() throws Exception {
        when(repository.findJammingEvents(true)).thenReturn(List.of(
                new JammingEventDto(
                        UUID.randomUUID(), "S1", "jamming_suspected",
                        433.0e6, 433.1e6, 0.94, 18.0, Instant.now(), null
                )
        ));

        mockMvc.perform(get("/api/jamming-events").param("active", "true"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].sensorCode").value("S1"))
                .andExpect(jsonPath("$[0].score").value(0.94));
    }
}
