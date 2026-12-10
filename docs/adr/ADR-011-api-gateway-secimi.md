# ADR-011: API Gateway ve Kenar Güvenlik Katmanı Seçimi (D-03)

- **Durum:** Kabul edildi (Faz 12 — 2026-12-10)
- **Karar Sahibi:** Osman Furkan Erkan
- **İlgili Bölüm:** `docs/KALKAN_PROJE.md` Bölüm 7.3, Bölüm 15 ve Bölüm 17 (D-03)

## Bağlam

KALKAN'ın 5 farklı dilde çalışan mikroservislerini dış dünyaya tek bir güvenli giriş kapısından sunmamız gerekiyor. Bu kapının JWT doğrulaması + rol bazlı yetkilendirme (`viewer` / `operator` / `admin`), Redis tabanlı hız sınırlaması (rate limiting → `HTTP 429`), W3C dağıtık izleme korelasyonu (`traceparent` + `X-Correlation-Id`) ve Prometheus RED metriklerini en düşük bellek ayak iziyle sağlaması gerekiyor.

## Seçenekler

1. **A. Spring Cloud Gateway (Java 21):** Kurumsal Java ekosistemiyle güçlü uyum, ancak ek bir JVM (~280–350 MiB RAM) gerektirir.
2. **B. Envoy Proxy:** C++ tabanlı, CNCF/K8s standardı, ancak özel iş kuralları için harici `ext_authz` servisi gerekir.
3. **C. Go 1.23 Özel Kenar Ağ Geçidi (`services/api-gateway`) + Keycloak Realm** — *Seçildi* (Envoy/K8s Ingress ile doğrudan uyumlu)

## Karar

**Seçenek C** seçildi:
- `services/api-gateway/` (`:8080`) Go 1.23 `httputil.ReverseProxy` üzerinde çalışır:
  - Tüm `/api/spectrum/**`, `/api/alerts/**`, `/api/telemetry/**`, `/api/scenarios/**`, `/api/plans/**`, `/api/orchestrator/**` yollarını ilgili iç servislere yönlendirir.
  - Keycloak `kalkan` realm rol yapısıyla (`realm_access.roles`: `viewer`, `operator`, `admin`) uyumlu JWT doğrulaması ve RBAC kural matrisi uygular (`viewer` salt-okunur, `operator` alarm/plan onaylar, `admin` senaryo yönetir).
  - Redis tabanlı sabit/kayan pencere hız sınırlayıcı (rate limiter) uygular.
  - Gelen her isteğe `X-Correlation-Id` ve W3C `traceparent` ekler, yapılandırılmış JSON erişim logu ve Prometheus RED metrikleri üretir.

## Sonuçlar

- **Artıları:** ~12–15 MiB canlı RAM (JVM Gateway'den ~20× hafif), ~25 MB statik Docker imajı, sıfır ek harici `ext_authz` bağımlılığı ve < 1 ms vekil gecikmesi.
- **Eksileri:** Çok büyük kurumsal yapılarda dinamik servis keşfi (xDS) ve mTLS mesh gerektiğinde önüne Envoy/Istio eklenmesi gerekir; Helm chart'taki `Ingress` buna hazır tasarlandı.
