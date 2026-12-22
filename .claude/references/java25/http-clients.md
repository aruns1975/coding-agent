---
id: java25/http-clients
title: Outbound HTTP Clients
code: HTTP
load_when: calling another service or third-party API over HTTP
related: [java25/context-propagation, java25/error-handling, java25/configuration]
---

# Outbound HTTP Clients

Outbound calls are declared as `@HttpExchange` interfaces and registered with Spring Boot 4's
HTTP Service Client support (`@ImportHttpServices`). Base URL and timeouts come from properties,
and cross-cutting concerns (context headers, auth) are added once per group with a configurer.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-HTTP-01 | MUST | Declare each downstream API as an `@HttpExchange` interface in the feature's `client` package. |
| J-HTTP-02 | MUST | Register clients with `@ImportHttpServices(group = "{{name}}", types = …)`. One group per downstream service. |
| J-HTTP-03 | MUST | Configure `base-url`, `connect-timeout` and `read-timeout` per group under `spring.http.serviceclient.{{group}}`, backed by env vars. |
| J-HTTP-04 | MUST | Add `RequestContextPropagator` to every client via a `RestClientHttpServiceGroupConfigurer` (J-CTX-06). |
| J-HTTP-05 | MUST | Client methods return DTO records specific to the downstream API. Map them to domain types in the service, not in the interface. |
| J-HTTP-06 | MUST | Translate downstream failures with `ErrorType.forDownstreamStatus` (J-ERR-08). A 404 meaning "absent" becomes `Optional.empty()` (J-ERR-13). |
| J-HTTP-07 | MUST NOT | Hand-build `RestTemplate`/`RestClient` instances per call or hardcode URLs. |
| J-HTTP-08 | MUST | Retry calls only as `@Retryable` steps, per `retry.md` (J-RETRY-02/05/08). |
| J-HTTP-09 | MUST | Put credentials (API keys, OAuth tokens) in headers via a group configurer that reads `@ConfigurationProperties`. Never put them in interface annotations. |

## Template — client interface

```java
package {{base.package}}.{{feature}}.client;

@HttpExchange(url = "/api/v1", accept = MediaType.APPLICATION_JSON_VALUE)
public interface {{Downstream}}Client {

    @GetExchange("/{{resources}}/{id}")
    {{Downstream}}Dto get(@PathVariable String id);

    @PostExchange(url = "/{{resources}}", contentType = MediaType.APPLICATION_JSON_VALUE)
    {{Downstream}}Dto create(@RequestBody Create{{Downstream}}Dto body);

    record {{Downstream}}Dto(String id, String status, Instant updatedAt) {}
    record Create{{Downstream}}Dto(String reference) {}
}
```

## Template — registration & cross-cutting config

```java
package {{base.package}}.config;

@Configuration(proxyBeanMethods = false)
@ImportHttpServices(group = "{{downstream}}", types = {{Downstream}}Client.class)
class HttpClientsConfig {

    @Bean
    RestClientHttpServiceGroupConfigurer contextPropagation(RequestContextPropagator propagator) {
        return groups -> groups.forEachClient((_, builder) -> builder.requestInterceptor(propagator));
    }
}
```

```yaml
spring:
  http:
    clients:
      connect-timeout: ${HTTP_CONNECT_TIMEOUT:2s}
    serviceclient:
      {{downstream}}:
        base-url: ${DOWNSTREAM_BASE_URL:http://localhost:9090}   # rename DOWNSTREAM_ to the service, e.g. CARRIER_
        read-timeout: ${DOWNSTREAM_READ_TIMEOUT:5s}
```

## Examples

### J-HTTP-06/08 — Translate failures in a retryable step

```java
@PublishOutcome("CarrierLookup")
@Retryable(predicate = RetryableFailure.class, maxRetries = 2, delay = 200, multiplier = 2, maxDelay = 1000, jitter = 100)
public Optional<CarrierInfo> findCarrier(@EventKey(value = "carrierId", log = true) String id) {
    try {
        return Optional.of(CarrierMapper.toDomain(carrierClient.get(id)));
    } catch (HttpClientErrorException.NotFound _) {
        return Optional.empty();                                  // absent is an answer, not an error (J-ERR-13)
    } catch (RestClientResponseException e) {                    // 429/5xx retryable, other 4xx not (J-ERR-08)
        throw ApplicationException.of(ErrorType.forDownstreamStatus(e.getStatusCode().value()), "Carrier lookup failed", e);
    } catch (ResourceAccessException e) {
        throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Carrier service unreachable", e);
    }
}
```

### J-HTTP-07 — No ad-hoc clients

```java
// ❌
var body = RestClient.create("http://carrier-svc:8080").get().uri("/api/v1/carriers/" + id).retrieve().body(String.class);
```

```java
// ✅ injected, configured, context-propagating
private final CarrierClient carrierClient;
```

## Testing

Use `MockRestServiceServer` or WireMock in a `@SpringBootTest` slice to assert path, headers
(including the context headers, J-HDR-09) and error translation. See `testing.md`.

## Review checklist

- [ ] J-HTTP-01/02 Client is an interface registered via `@ImportHttpServices`.
- [ ] J-HTTP-03 Base URL and timeouts come from config, never code.
- [ ] J-HTTP-04 Context propagation interceptor applied.
- [ ] J-HTTP-06 404/5xx/timeout are translated at the service.
- [ ] J-HTTP-09 No secrets in annotations or code.
