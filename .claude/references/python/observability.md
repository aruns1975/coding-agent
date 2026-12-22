---
id: python/observability
title: Observability — Logging, Metrics, Health
code: OBS
load_when: adding logs, metrics, health checks, or scaffolding any service
related: [python/context-propagation, python/operation-events, python/error-handling]
---

# Observability — Logging, Metrics, Health

Structured JSON logs via `structlog`, Prometheus metrics on `/metrics`, and separate liveness and
readiness endpoints. Log lines carry a fixed set of context fields **automatically**, with the **same
field names as the Java services**, so one query works across languages. Developers write an event
name plus the IDs that matter. Operation outcomes are logged by one listener, not by hand.

## Log fields

| Field | Source | On |
|---|---|---|
| `timestamp`, `level`, `logger`, `event`, `exception` | structlog processors | every line |
| `service`, `version`, `environment` | bound once in `configure_logging` | every line |
| `requestId`, `sourceSystem`, `tenantId`, `requestedBy` | context middlewares (PY-CTX-07) | every line in a request/message |
| `traceId`, `spanId` | OpenTelemetry instrumentation, when enabled | every line when tracing is on |
| `operation` | `@publish_outcome` (PY-EVT) | every line inside a decorated method |
| `<entity>Id` (`shipmentId`, `transferId`) | key-value at the call site, or `EventKey(log=True)` | lines about that entity |
| `outcome`, `durationMs`, `attempt`, `errorCode`, `retryable` | `log_operation_outcome` listener | outcome lines |

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-OBS-01 | MUST | Log with `structlog.get_logger(__name__)`. The event is a constant `snake_case` name (`"shipment_created"`), and data goes in key-value fields. |
| PY-OBS-02 | MUST NOT | Use f-strings or `%` formatting to build log events. |
| PY-OBS-03 | MUST | The context fields in the table come only from structlog contextvars bound by middleware and decorators. Never pass `requestId`, `tenantId`, etc. by hand. |
| PY-OBS-04 | MUST | Emit JSON logs in deployed environments (`LOG_JSON=true`) and console format locally. |
| PY-OBS-05 | MUST | Levels: `error` = needs human action, `warning` = degraded but handled, `info` = business milestones, `debug` = diagnostics. |
| PY-OBS-06 | MUST NOT | Log secrets, tokens, request/response bodies, `EventKey` payloads or PII. IDs only. |
| PY-OBS-07 | MUST | Expose Prometheus metrics at `/metrics`. Counters for created/updated/failed domain events, histograms for operation and outbound-call latency. |
| PY-OBS-08 | MUST | Metric names are `snake_case` `{domain}_{entity}_{action}` with base units (`_seconds`, `_bytes`). Counters end in `_total` (added by the client). |
| PY-OBS-09 | MUST NOT | Use unbounded label values (tenant, IDs, emails, raw paths). IDs belong in logs. |
| PY-OBS-10 | MUST | Provide `/health/live` (process only) and `/health/ready` (checks DB and critical deps). Neither requires auth, and neither is under `/api`. |
| PY-OBS-11 | SHOULD | Route stdlib `logging` (uvicorn, sqlalchemy) through the same JSON format. |
| PY-OBS-15 | MUST | Domain IDs are fields named `<entity>Id` (camelCase, the same as Java). Never bind them to contextvars, because they change within one request. |
| PY-OBS-16 | MUST NOT | Log function entry/exit, or "succeeded"/"failed" for `@publish_outcome` methods. `log_operation_outcome` writes one line per outcome. |
| PY-OBS-17 | MUST | Use `EventKey(log=True)` only on opaque IDs. |
| PY-OBS-19 | MUST | A traceback is logged once, at the error handler (PY-ERR-04). Outcome and attempt lines carry `errorCode` only. |

## Template — `core/logging.py`

```python
"""structlog configuration."""

import logging
import sys

import structlog


def configure_logging(level: str, *, json: bool, service: str, version: str, environment: str) -> None:
    shared: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    renderer: structlog.types.Processor = (
        structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    )
    tail: list[structlog.types.Processor] = [structlog.processors.dict_tracebacks] if json else []
    structlog.configure(
        processors=[*shared, *tail, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        logger_factory=structlog.PrintLoggerFactory(sys.stdout),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service, version=version, environment=environment)
```

## Template — `common/outcome_logging.py` (PY-OBS-16/19)

```python
"""One log line per operation outcome. Synchronous: it runs inside the request's log context."""

import structlog

from {{package}}.common.errors import AppError, ErrorType
from {{package}}.common.events import (OperationAttemptFailed, OperationEvent, OperationFailed,
                                       OperationSucceeded, bus)

log = structlog.get_logger("operation")


@bus.listener(OperationEvent)
async def log_operation_outcome(event: OperationEvent) -> None:
    ctx = event.context
    fields: dict[str, object] = {k: ctx.key(k) for k in ctx.logged_keys} | {"outcome": event.outcome}
    match event:
        case OperationSucceeded():
            log.info("operation_outcome", durationMs=round(event.duration_s * 1000), **fields)
        case OperationAttemptFailed():
            log.warning("operation_outcome", attempt=event.attempt, errorCode=_code(event.error), **fields)
        case OperationFailed():
            log.warning("operation_outcome", retryable=event.retryable, errorCode=_code(event.error),
                        durationMs=round(event.duration_s * 1000), **fields)


def _code(error: BaseException) -> str:
    return error.type.code if isinstance(error, AppError) else ErrorType.INTERNAL.code
```

## Template — metrics and health

```python
# core/metrics.py
from prometheus_client import Counter, Histogram

{{FEATURE}}_CREATED = Counter("{{domain}}_{{entity}}_created", "{{Entity}}s created", ["mode"])
DOWNSTREAM_LATENCY = Histogram("{{domain}}_downstream_call_seconds", "Outbound call latency", ["target", "outcome"])
```

```python
# core/health.py
router = APIRouter(prefix="/health", tags=["health"], include_in_schema=False)

@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "UP"}

@router.get("/ready")
async def ready(session: SessionDep, response: Response) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "DOWN"}
    return {"status": "UP"}
```

In `create_app()`: `app.include_router(health_router)` and `app.mount("/metrics", make_asgi_app())`.

## Example

```python
# ❌ data in the event, PII, hand-added context
log.info(f"Created shipment {shipment.id} for {user.email} tenant {tenant_id}")

# ✅
log.info("shipment_created", shipmentId=str(shipment.id), status=shipment.status)
{{FEATURE}}_CREATED.labels(mode=shipment.mode).inc()
```

## Review checklist

- [ ] PY-OBS-01/02 Constant event names with fields. No f-strings in log calls.
- [ ] PY-OBS-03 No hand-added context fields.
- [ ] PY-OBS-06/17 No PII, bodies or payloads. `log=True` only on IDs.
- [ ] PY-OBS-15/16 `<entity>Id` key-values. No entry/exit or hand-written outcome logs.
- [ ] PY-OBS-07/09 New operations are counted and timed. Labels are low-cardinality.
- [ ] PY-OBS-10 Live and ready endpoints exist. Ready checks dependencies.
