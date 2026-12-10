package com.kalkan.orchestrator.infrastructure;

import com.kalkan.orchestrator.application.DownstreamGateway;
import com.kalkan.orchestrator.model.SagaDtos.NetSimKpi;
import com.kalkan.orchestrator.model.SagaDtos.OptimizationOutcome;
import com.kalkan.orchestrator.model.SagaDtos.ScenarioSnapshot;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

/**
 * Alt servislere zaman aşımlı (timeout) HTTP çağrıları yapan adaptör.
 * [DİKKAT] Her çağrıda açık bağlantı + okuma zaman aşımı (default 8 sn) tanımlıdır;
 *          alt servis yanıt vermezse Saga kilitlenmeden FAILED durumuna geçer.
 */
@Component
public class HttpDownstreamGateway implements DownstreamGateway {

    private static final ParameterizedTypeReference<List<Map<String, Object>>> LIST_OF_MAPS =
            new ParameterizedTypeReference<>() {};
    private static final ParameterizedTypeReference<Map<String, Object>> MAP_TYPE =
            new ParameterizedTypeReference<>() {};

    private final RestClient client;
    private final String scenarioUrl;
    private final String propagationUrl;
    private final String optimizerUrl;
    private final String netsimUrl;

    public HttpDownstreamGateway(
            @Value("${kalkan.clients.scenario-url}") String scenarioUrl,
            @Value("${kalkan.clients.propagation-url}") String propagationUrl,
            @Value("${kalkan.clients.optimizer-url}") String optimizerUrl,
            @Value("${kalkan.clients.netsim-url}") String netsimUrl,
            @Value("${kalkan.clients.timeout-ms:8000}") int timeoutMs) {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(Duration.ofMillis(Math.min(timeoutMs, 4000)));
        factory.setReadTimeout(Duration.ofMillis(timeoutMs));
        this.client = RestClient.builder().requestFactory(factory).build();
        this.scenarioUrl = scenarioUrl;
        this.propagationUrl = propagationUrl;
        this.optimizerUrl = optimizerUrl;
        this.netsimUrl = netsimUrl;
    }

    @Override
    public ScenarioSnapshot fetchScenarioSnapshot(UUID scenarioId) {
        List<Map<String, Object>> units = client.get()
                .uri(scenarioUrl + "/api/scenarios/{id}/units", scenarioId)
                .retrieve()
                .body(LIST_OF_MAPS);
        List<Map<String, Object>> sites = client.get()
                .uri(scenarioUrl + "/api/scenarios/{id}/sites", scenarioId)
                .retrieve()
                .body(LIST_OF_MAPS);
        List<Map<String, Object>> zones = client.get()
                .uri(scenarioUrl + "/api/scenarios/{id}/jamming-zones", scenarioId)
                .retrieve()
                .body(LIST_OF_MAPS);
        return new ScenarioSnapshot(
                units == null ? List.of() : units,
                sites == null ? List.of() : sites,
                zones == null ? List.of() : zones);
    }

    @Override
    public Map<String, Object> computePropagationMatrix(ScenarioSnapshot snapshot) {
        Map<String, Object> payload = buildPropagationPayload(snapshot, snapshot.sites());
        Map<String, Object> result = client.post()
                .uri(propagationUrl + "/api/propagation/matrix")
                .contentType(MediaType.APPLICATION_JSON)
                .body(payload)
                .retrieve()
                .body(MAP_TYPE);
        if (result == null) {
            throw new IllegalStateException("Empty response from propagation-svc /matrix");
        }
        return result;
    }

    @Override
    @SuppressWarnings("unchecked")
    public OptimizationOutcome optimizeRelays(Map<String, Object> matrix, String algorithm, int maxRelays) {
        Map<String, Object> req = Map.of(
                "algorithm", algorithm,
                "maxRelays", maxRelays,
                "coverageMatrix", matrix);
        Map<String, Object> body = client.post()
                .uri(optimizerUrl + "/api/optimize")
                .contentType(MediaType.APPLICATION_JSON)
                .body(req)
                .retrieve()
                .body(MAP_TYPE);
        if (body == null) {
            throw new IllegalStateException("Empty response from optimizer-svc /api/optimize");
        }
        List<String> selected = ((List<Object>) body.get("selectedSiteIds"))
                .stream()
                .map(Object::toString)
                .toList();
        return new OptimizationOutcome(
                String.valueOf(body.get("algorithm")),
                selected,
                asDouble(body.get("connectedRatio")),
                asDouble(body.get("avgSinrDb")),
                asInt(body.get("relayCount")),
                asDouble(body.get("score")));
    }

    @Override
    @SuppressWarnings("unchecked")
    public NetSimKpi simulateSelectedRelays(ScenarioSnapshot snapshot, List<String> selectedSiteIds) {
        Set<String> chosen = new HashSet<>(selectedSiteIds);
        List<Map<String, Object>> selectedSites = snapshot.sites().stream()
                .filter(s -> chosen.contains(String.valueOf(s.get("id"))))
                .toList();

        // 1) Seçili röleler için birim bazında gerçek SINR linklerini propagation-svc'den al
        Map<String, Object> evalPayload = buildPropagationPayload(snapshot, selectedSites);
        Map<String, Object> evalRes = client.post()
                .uri(propagationUrl + "/api/propagation/evaluate")
                .contentType(MediaType.APPLICATION_JSON)
                .body(evalPayload)
                .retrieve()
                .body(MAP_TYPE);
        if (evalRes == null) {
            throw new IllegalStateException("Empty response from propagation-svc /evaluate");
        }

        // 2) netsim-svc çok-sekmeli graf simülasyonu
        List<Map<String, Object>> relaysIn = new ArrayList<>();
        for (Map<String, Object> s : selectedSites) {
            relaysIn.add(Map.of(
                    "siteId", String.valueOf(s.get("id")),
                    "name", String.valueOf(s.getOrDefault("name", "")),
                    "lat", asDouble(s.get("lat")),
                    "lon", asDouble(s.get("lon"))));
        }
        Map<String, Object> simReq = Map.of(
                "selectedRelays", relaysIn,
                "links", evalRes.getOrDefault("links", List.of()));

        Map<String, Object> simRes = client.post()
                .uri(netsimUrl + "/api/netsim/simulate")
                .contentType(MediaType.APPLICATION_JSON)
                .body(simReq)
                .retrieve()
                .body(MAP_TYPE);
        if (simRes == null) {
            throw new IllegalStateException("Empty response from netsim-svc /api/netsim/simulate");
        }

        return new NetSimKpi(
                asDouble(simRes.get("connectedRatio")),
                asDouble(simRes.get("avgLatencyMs")),
                asDouble(simRes.get("packetLossPct")),
                asInt(simRes.get("relayCount")),
                asDouble(simRes.get("score")));
    }

    @Override
    public UUID saveProposedPlan(
            UUID scenarioId,
            UUID sagaId,
            String triggerType,
            String algorithm,
            List<String> selectedSiteIds,
            NetSimKpi kpi) {
        Map<String, Object> body = new HashMap<>();
        body.put("sagaId", sagaId.toString());
        body.put("triggerType", triggerType);
        body.put("algorithm", algorithm);
        body.put("selectedSiteIds", selectedSiteIds);
        body.put("connectedRatio", kpi.connectedRatio());
        body.put("avgLatencyMs", kpi.avgLatencyMs());
        body.put("packetLossPct", kpi.packetLossPct());
        body.put("relayCount", kpi.relayCount());
        body.put("score", kpi.score());

        Map<String, Object> created = client.post()
                .uri(scenarioUrl + "/api/scenarios/{id}/plans", scenarioId)
                .contentType(MediaType.APPLICATION_JSON)
                .body(body)
                .retrieve()
                .body(MAP_TYPE);
        if (created == null || created.get("id") == null) {
            throw new IllegalStateException("scenario-svc did not return created plan id");
        }
        return UUID.fromString(created.get("id").toString());
    }

    private static Map<String, Object> buildPropagationPayload(
            ScenarioSnapshot snapshot, List<Map<String, Object>> sites) {
        List<Map<String, Object>> unitsOut = new ArrayList<>();
        for (Map<String, Object> u : snapshot.units()) {
            unitsOut.add(Map.of(
                    "unitId", String.valueOf(u.get("unitId")),
                    "callsign", String.valueOf(u.getOrDefault("callsign", "")),
                    "lat", asDouble(u.get("lat")),
                    "lon", asDouble(u.get("lon")),
                    "altitudeM", asDouble(u.get("altitudeM"))));
        }

        List<Map<String, Object>> relaysOut = new ArrayList<>();
        for (Map<String, Object> s : sites) {
            relaysOut.add(Map.of(
                    "siteId", String.valueOf(s.get("id")),
                    "name", String.valueOf(s.getOrDefault("name", "")),
                    "lat", asDouble(s.get("lat")),
                    "lon", asDouble(s.get("lon")),
                    "elevationM", asDouble(s.get("elevationM")),
                    "mastHeightM", asDouble(s.getOrDefault("maxMastHeightM", 15.0))));
        }

        List<Map<String, Object>> jammersOut = new ArrayList<>();
        for (Map<String, Object> z : snapshot.jammingZones()) {
            jammersOut.add(Map.of(
                    "jammerId", String.valueOf(z.getOrDefault("sensorCode", "J1")),
                    "lat", asDouble(z.get("centerLat")),
                    "lon", asDouble(z.get("centerLon")),
                    "severity", Math.min(1.0, Math.max(0.1, asDouble(z.getOrDefault("severity", 0.85)))),
                    "txPowerDbm", 42.0));
        }

        return Map.of(
                "units", unitsOut,
                "relays", relaysOut,
                "jammingZones", jammersOut);
    }

    private static double asDouble(Object v) {
        return v instanceof Number n ? n.doubleValue() : Double.parseDouble(String.valueOf(v));
    }

    private static int asInt(Object v) {
        return v instanceof Number n ? n.intValue() : Integer.parseInt(String.valueOf(v));
    }
}
