package com.kalkan.scenario.api;

import static org.springframework.web.servlet.function.RouterFunctions.route;
import static org.springframework.web.servlet.function.ServerResponse.badRequest;
import static org.springframework.web.servlet.function.ServerResponse.notFound;
import static org.springframework.web.servlet.function.ServerResponse.ok;
import static org.springframework.web.servlet.function.ServerResponse.status;

import com.kalkan.scenario.api.dto.ScenarioDtos.CreatePlanRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.CreateScenarioRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.PlanDecisionRequest;
import com.kalkan.scenario.api.dto.ScenarioDtos.UpdateScenarioRequest;
import com.kalkan.scenario.application.OptimisticLockConflictException;
import com.kalkan.scenario.application.ScenarioService;
import java.util.Map;
import java.util.UUID;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;
import org.springframework.web.servlet.function.RouterFunction;
import org.springframework.web.servlet.function.ServerRequest;
import org.springframework.web.servlet.function.ServerResponse;

/**
 * KALKAN Modül B senaryo ve PostGIS uzamsal sorgu HTTP uç noktaları.
 * [NEDEN] Spring WebMvc fonksiyonel yönlendirme (RouterFunction) kullanarak tüm uçları
 *         tek bir okunaklı haritada topluyor ve çakışma durumlarını (409) doğrudan yakalıyoruz.
 */
@Configuration
public class ScenarioRoutes {

    @Bean
    WebMvcConfigurer kalkanScenarioCors() {
        return new WebMvcConfigurer() {
            @Override
            public void addCorsMappings(CorsRegistry registry) {
                registry.addMapping("/api/**")
                        .allowedOrigins("*")
                        .allowedMethods("GET", "POST", "PUT", "OPTIONS");
            }
        };
    }

    @Bean
    RouterFunction<ServerResponse> kalkanScenarioEndpoints(ScenarioService svc) {
        return route()
                .GET("/api/scenarios", req -> ok().body(svc.listScenarios()))
                .POST("/api/scenarios", req -> handleCreate(req, svc))
                .GET("/api/scenarios/{id}", req -> handleGetOne(req, svc))
                .PUT("/api/scenarios/{id}", req -> handleUpdate(req, svc))
                .GET("/api/scenarios/{id}/units", req -> ok().body(svc.listLatestUnits(parseId(req))))
                .GET("/api/scenarios/{id}/units/in-area", req -> handleSpatialQuery(req, svc))
                .GET("/api/scenarios/{id}/sites", req -> ok().body(svc.listRelaySites(parseId(req))))
                .GET("/api/scenarios/{id}/jamming-zones", req -> ok().body(svc.listActiveJammingZones(parseId(req))))
                .GET("/api/scenarios/{id}/plans", req -> ok().body(svc.listPlans(parseId(req))))
                .POST("/api/scenarios/{id}/plans", req -> handleCreatePlan(req, svc))
                .POST("/api/plans/{id}/approve", req -> handlePlanDecision(req, svc, true))
                .POST("/api/plans/{id}/reject", req -> handlePlanDecision(req, svc, false))
                .build();
    }

    private ServerResponse handleCreate(ServerRequest req, ScenarioService svc) {
        try {
            CreateScenarioRequest body = req.body(CreateScenarioRequest.class);
            if (body.name() == null || body.name().isBlank()) {
                return badRequest().body(Map.of("error", "scenario name is required"));
            }
            return status(HttpStatus.CREATED)
                    .body(svc.createScenario(body.name(), body.description(), body.createdBy()));
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", ex.getMessage()));
        }
    }

    private ServerResponse handleGetOne(ServerRequest req, ScenarioService svc) {
        return svc.getScenario(parseId(req))
                .map(dto -> ok().body(dto))
                .orElseGet(() -> notFound().build());
    }

    private ServerResponse handleUpdate(ServerRequest req, ScenarioService svc) {
        try {
            UUID id = parseId(req);
            UpdateScenarioRequest body = req.body(UpdateScenarioRequest.class);
            return ok().body(svc.updateScenario(id, body.description(), body.status(), body.expectedVersion()));
        } catch (OptimisticLockConflictException ex) {
            // [ÖĞREN] İyimser kilitleme çakışması: HTTP 409 Conflict!
            return status(HttpStatus.CONFLICT).body(Map.of(
                    "error", "optimistic_lock_conflict",
                    "scenarioId", ex.getScenarioId().toString(),
                    "expectedVersion", ex.getExpectedVersion()));
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", ex.getMessage()));
        }
    }

    private ServerResponse handleSpatialQuery(ServerRequest req, ScenarioService svc) {
        try {
            UUID id = parseId(req);
            double lat = Double.parseDouble(req.param("lat").orElseThrow());
            double lon = Double.parseDouble(req.param("lon").orElseThrow());
            double radiusM = Double.parseDouble(req.param("radiusM").orElse("3000"));
            return ok().body(svc.findUnitsInArea(id, lat, lon, radiusM));
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", "Invalid spatial parameters: " + ex.getMessage()));
        }
    }

    private ServerResponse handleCreatePlan(ServerRequest req, ScenarioService svc) {
        try {
            UUID scenarioId = parseId(req);
            CreatePlanRequest body = req.body(CreatePlanRequest.class);
            return status(HttpStatus.CREATED).body(svc.createProposedPlan(scenarioId, body));
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", ex.getMessage()));
        }
    }

    private ServerResponse handlePlanDecision(ServerRequest req, ScenarioService svc, boolean approve) {
        try {
            UUID planId = parseId(req);
            String actor = "osman-operator";
            try {
                PlanDecisionRequest body = req.body(PlanDecisionRequest.class);
                if (body != null && body.actor() != null && !body.actor().isBlank()) {
                    actor = body.actor();
                }
            } catch (Exception ignored) {
                // Boş gövde ile yapılan onay çağrılarında varsayılan aktör kullanılır
            }
            var result = approve ? svc.approvePlan(planId, actor) : svc.rejectPlan(planId, actor);
            return result.map(dto -> ok().body(dto)).orElseGet(() -> notFound().build());
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", ex.getMessage()));
        }
    }

    private static UUID parseId(ServerRequest req) {
        return UUID.fromString(req.pathVariable("id"));
    }
}
