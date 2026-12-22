---
id: java25/observability
title: Observability — Logging, Metrics, Health
code: OBS
load_when: adding logs, metrics, health checks, or scaffolding any service
related: [java25/context-propagation, java25/operation-events, java25/error-handling]
---

# Observability — Logging, Metrics, Health

Every service emits structured JSON logs (ECS), Micrometer metrics scraped by Prometheus, and
Kubernetes liveness/readiness probes on a separate management port. Log lines carry a fixed set of
context fields **automatically**. Developers write a constant message plus the IDs that matter.
Operation outcomes are logged by one listener, not by hand.

## Log fields

| Field | Source | On |
|---|---|---|
| `@timestamp`, `log.level`, `log.logger`, `process.thread.name`, `message`, `error.*` | ECS format | every line |
| `service.name`, `service.version`, `service.environment` | `logging.structured.ecs.service.*` | every line |
| `requestId`, `sourceSystem`, `tenantId`, `requestedBy` | MDC, context filters (J-CTX-07) | every line in a request/message |
| `traceId`, `spanId` | MDC, Micrometer Tracing | every line when tracing is on |
| `operation` | MDC, `@PublishOutcome` interceptor | every line inside an annotated method |
| `<entity>Id` (`shipmentId`, `transferId`) | `addKeyValue` at the call site, or `@EventKey(log = true)` | lines about that entity |
| `outcome`, `durationMs`, `attempt`, `errorCode`, `errorClass`, `retryable` | `OperationOutcomeLogger` | outcome lines |

## Rules

### Logging

| ID | Level | Rule |
|---|---|---|
| J-OBS-01 | MUST | Log through SLF4J (`@Slf4j`). Never concatenate strings. |
| J-OBS-02 | MUST | Emit structured JSON in deployed environments: `logging.structured.format.console: ${LOG_FORMAT:ecs}`, with `service.version`/`environment` set. |
| J-OBS-03 | MUST | The context fields in the table come only from the MDC (filters, interceptors). Never add `requestId`, `tenantId`, etc. by hand. |
| J-OBS-04 | MUST | Levels: `ERROR` = needs human action, `WARN` = degraded but handled, `INFO` = business milestones, `DEBUG` = diagnostics. Filters/interceptors log at `DEBUG`. |
| J-OBS-05 | MUST NOT | Log secrets, tokens, request/response bodies, `@EventKey` payloads or PII (emails, phone numbers, names, addresses). IDs only. |
| J-OBS-06 | MUST | `message` is a constant, human-readable sentence (`"Shipment created"`). Variable data goes in `addKeyValue`, never in the message. |
| J-OBS-15 | MUST | Domain IDs are explicit key-values named `<entity>Id`. Never put them in the MDC: they change within one request (fan-out, nested steps). |
| J-OBS-16 | MUST NOT | Log method entry/exit, or "succeeded"/"failed" for `@PublishOutcome` methods. `OperationOutcomeLogger` writes one line per outcome. |
| J-OBS-17 | MUST | `@EventKey(log = true)` only on opaque IDs. Payload keys stay `log = false` (the default). |
| J-OBS-18 | MUST | `traceId`/`spanId` come from Micrometer Tracing. Never generate or set them by hand. `requestId` is separate and always present. |
| J-OBS-19 | MUST | An exception's stack trace is logged once, at the boundary (J-ERR-04). Outcome and attempt lines carry `errorCode`/`errorClass` only. |

### Metrics

| ID | Level | Rule |
|---|---|---|
| J-OBS-07 | MUST | Expose `/actuator/prometheus` on the management port. |
| J-OBS-08 | MUST | Instrument every domain event: a counter on created/updated/failed, and a timer on processing operations and outbound calls. |
| J-OBS-09 | MUST | Metric names are `dot.case` (`{domain}.{entity}.{action}`). Micrometer converts them to `snake_case` for Prometheus. |
| J-OBS-10 | MUST NOT | Use unbounded tag values (tenant, IDs, emails, raw URLs). Tags are low-cardinality enums (status, outcome, carrier type). IDs belong in logs. |
| J-OBS-11 | SHOULD | Prefer `@Observed`/`@Timed`/`@Counted` for simple cases, and `MeterRegistry` for dynamic tags. |

### Health

| ID | Level | Rule |
|---|---|---|
| J-OBS-12 | MUST | Enable probes (`management.endpoint.health.probes.enabled: true`) on a separate port (`MANAGEMENT_PORT:8081`). |
| J-OBS-13 | MUST | Liveness checks only the process itself. DB, cache and broker indicators belong in **readiness** only. |
| J-OBS-14 | MUST | `show-details: when-authorized`. |

## Examples

### J-OBS-05/06/15 — Constant message, IDs as key-values

```java
// ❌ data in the message, PII, payload, hand-added context
log.info("Created shipment " + shipment + " for " + user.getEmail() + " tenant " + tenantId);

// ✅
log.atInfo().setMessage("Shipment created")
   .addKeyValue("shipmentId", shipment.getId())
   .addKeyValue("status", shipment.getStatus())
   .log();
```

Resulting line (abridged):

```json
{"@timestamp":"…","log":{"level":"INFO"},"service":{"name":"shipment-service","version":"1.4.2"},
 "message":"Shipment created","requestId":"7f3c…","sourceSystem":"web-portal","tenantId":"acme",
 "requestedBy":"u-81723","traceId":"803b…","spanId":"3425…","operation":"ShipmentCreate",
 "shipmentId":"0192…","status":"BOOKED"}
```

## Template — `common/events/OperationOutcomeLogger.java` (J-OBS-16/19)

```java
@Slf4j
@Component
class OperationOutcomeLogger {

    @EventListener                                   // synchronous: the MDC still holds request + operation
    void on(OperationEvent event) {
        LoggingEventBuilder line = switch (event) {
            case OperationSucceeded e -> log.atInfo().addKeyValue("durationMs", e.duration().toMillis());
            case OperationAttemptFailed e -> withError(log.atWarn(), e.error()).addKeyValue("attempt", e.attempt());
            case OperationFailed e -> withError(log.atWarn(), e.error())
                    .addKeyValue("retryable", e.retryable()).addKeyValue("durationMs", e.duration().toMillis());
        };
        var context = event.context();
        context.loggedKeys().forEach(key -> line.addKeyValue(key, context.key(key)));    // J-OBS-17
        line.addKeyValue("outcome", event.outcome()).setMessage("Operation outcome").log();
    }

    private static LoggingEventBuilder withError(LoggingEventBuilder line, Throwable error) {
        String code = error instanceof ApplicationException ae ? ae.type().code() : ErrorType.INTERNAL.code();
        return line.addKeyValue("errorCode", code).addKeyValue("errorClass", error.getClass().getSimpleName());
    }
}
```

## Template — application.yaml additions

```yaml
logging:
  structured:
    format:
      console: ${LOG_FORMAT:ecs}        # set LOG_FORMAT= (empty) locally for plain text
    ecs:
      service:
        version: ${APP_VERSION:unknown}
        environment: ${FK_ENV:local}         # org-wide env name, set by Helm
  level:
    root: ${LOG_LEVEL_ROOT:INFO}
    {{base.package}}: ${LOG_LEVEL_APP:INFO}

management:
  server:
    port: ${MANAGEMENT_PORT:8081}
  endpoints:
    web:
      exposure:
        include: health,info,prometheus
  endpoint:
    health:
      probes:
        enabled: true
      show-details: when-authorized
      group:
        liveness:
          include: livenessState
        readiness:
          include: readinessState,db         # add redis, kafka… as used
  metrics:
    tags:
      application: ${spring.application.name}
```

## Review checklist

- [ ] J-OBS-03/06 Messages are constant. No hand-added context fields.
- [ ] J-OBS-05/17 No PII, bodies or payloads logged. `@EventKey(log = true)` only on IDs.
- [ ] J-OBS-15 Domain IDs are `<entity>Id` key-values, not MDC.
- [ ] J-OBS-16 No entry/exit or hand-written outcome logs for `@PublishOutcome` methods.
- [ ] J-OBS-08/10 New operations have metrics. No high-cardinality tags.
- [ ] J-OBS-13 External dependencies are in readiness, not liveness.
