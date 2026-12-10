package com.kalkan.orchestrator.api;

import static org.springframework.web.servlet.function.RouterFunctions.route;
import static org.springframework.web.servlet.function.ServerResponse.badRequest;
import static org.springframework.web.servlet.function.ServerResponse.notFound;
import static org.springframework.web.servlet.function.ServerResponse.ok;
import static org.springframework.web.servlet.function.ServerResponse.status;

import com.kalkan.orchestrator.application.ReplanSagaService;
import com.kalkan.orchestrator.application.SagaLockBusyException;
import com.kalkan.orchestrator.model.SagaDtos.ReplanRequest;
import com.kalkan.orchestrator.model.SagaDtos.SagaDto;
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
 * mission-orchestrator HTTP yönlendirme ve CORS yapılandırması (:8086).
 */
@Configuration
public class OrchestratorRoutes {

    @Bean
    WebMvcConfigurer kalkanOrchestratorCors() {
        return new WebMvcConfigurer() {
            @Override
            public void addCorsMappings(CorsRegistry registry) {
                registry.addMapping("/api/**")
                        .allowedOrigins("*")
                        .allowedMethods("GET", "POST", "OPTIONS");
            }
        };
    }

    @Bean
    RouterFunction<ServerResponse> kalkanOrchestratorEndpoints(ReplanSagaService svc) {
        return route()
                .POST("/api/orchestrator/replan", req -> handleReplan(req, svc))
                .GET("/api/orchestrator/sagas", req -> {
                    int limit = Integer.parseInt(req.param("limit").orElse("15"));
                    return ok().body(svc.listRecentSagas(limit));
                })
                .GET("/api/orchestrator/sagas/{id}", req -> svc.getSaga(UUID.fromString(req.pathVariable("id")))
                        .map(dto -> ok().body(dto))
                        .orElseGet(() -> notFound().build()))
                .build();
    }

    private ServerResponse handleReplan(ServerRequest req, ReplanSagaService svc) {
        try {
            ReplanRequest body = null;
            try {
                body = req.body(ReplanRequest.class);
            } catch (Exception ignored) {
                // Boş gövde ile tetiklemede varsayılan Ankara senaryosu ve GA kullanılır
            }
            UUID scenarioId = (body != null && body.scenarioId() != null)
                    ? body.scenarioId()
                    : ReplanSagaService.DEFAULT_SCENARIO_ID;
            String trigger = (body != null && body.triggerType() != null) ? body.triggerType() : "manual";
            String algo = (body != null && body.algorithm() != null) ? body.algorithm() : "ga";
            int maxRelays = (body != null && body.maxRelays() != null) ? body.maxRelays() : 3;
            String corrId = req.headers().firstHeader("X-Correlation-Id");

            SagaDto saga = svc.executeReplan(scenarioId, trigger, algo, maxRelays, corrId);
            HttpStatus code = "PROPOSED".equals(saga.state()) ? HttpStatus.CREATED : HttpStatus.BAD_GATEWAY;
            return status(code).body(saga);
        } catch (SagaLockBusyException busy) {
            return status(HttpStatus.CONFLICT).body(Map.of(
                    "error", "replan_lock_busy",
                    "scenarioId", busy.getScenarioId().toString()));
        } catch (Exception ex) {
            return badRequest().body(Map.of("error", ex.getMessage()));
        }
    }
}
