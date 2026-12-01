package com.kalkan.spectrumquery.api;

import com.kalkan.spectrumquery.api.dto.DetectionDto;
import com.kalkan.spectrumquery.api.dto.FrameDto;
import com.kalkan.spectrumquery.api.dto.JammingEventDto;
import com.kalkan.spectrumquery.api.dto.SensorDto;
import com.kalkan.spectrumquery.application.SpectrumRepository;
import java.time.Instant;
import java.util.List;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.CrossOrigin;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/**
 * Modül A CQRS okuma (sorgu) REST API'si (Bölüm 10.3, FR-A12).
 */
@CrossOrigin(origins = "*")
@RestController
@RequestMapping("/api")
public class SpectrumQueryController {

    private final SpectrumRepository repository;

    public SpectrumQueryController(SpectrumRepository repository) {
        this.repository = repository;
    }

    @GetMapping("/sensors")
    public List<SensorDto> getSensors() {
        return repository.findAllSensors();
    }

    @GetMapping("/sensors/{sensorCode}/detections")
    public List<DetectionDto> getSensorDetections(
            @PathVariable String sensorCode,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to,
            @RequestParam(required = false) String label
    ) {
        if (from != null && to != null && to.isBefore(from)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "'to' zamani 'from' zamanindan once olamaz");
        }
        return repository.findDetections(sensorCode, from, to, label);
    }

    @GetMapping("/jamming-events")
    public List<JammingEventDto> getJammingEvents(
            @RequestParam(defaultValue = "false") boolean active
    ) {
        return repository.findJammingEvents(active);
    }

    @GetMapping("/sensors/{sensorCode}/frames")
    public List<FrameDto> getSensorFrames(
            @PathVariable String sensorCode,
            @RequestParam(defaultValue = "16") int limit
    ) {
        return repository.findRecentFrames(sensorCode, limit);
    }
}
