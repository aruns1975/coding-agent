---
id: python/observability
title: Observability — Logging, Correlation, Metrics, Health
code: OBS
load_when: adding logs, metrics, health checks, middleware, or scaffolding any service
related: [python/async-concurrency, python/error-handling]
---

# Observability — Logging, Correlation, Metrics, Health

Structured JSON logs via `structlog`, correlated per request through `contextvars`; Prometheus
metrics on `/metrics`; separate liveness and readiness endpoints.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-OBS-01 | MUST | Log with `structlog.get_logger(__name__)`. Use event names in `snake_case` plus key-value fields: `log.info("shipment_created", shipment_id=…)`. |
| PY-OBS-02 | MUST NOT | Use f-strings or `%` formatting to build log messages. Data goes in fields. |
| PY-OBS-03 | MUST | Emit JSON logs in deployed environments (`LOG_JSON=true`) and console format locally. |
| PY-OBS-04 | MUST | A correlation-ID middleware reads `X-Correlation-Id` (or generates one), stores it in a `ContextVar`, binds it to structlog contextvars, and echoes it on the response. |
| PY-OBS-05 | MUST | Levels: `error` = needs human action, `warning` = degraded but handled, `info` = business milestones, `debug` = diagnostics. |
| PY-OBS-06 | MUST NOT | Log secrets, tokens, full payloads or PII. |
| PY-OBS-07 | MUST | Expose Prometheus metrics at `/metrics`. Counters for created/updated/failed domain events, histograms for operation and outbound-call latency. |
| PY-OBS-08 | MUST | Metric names are `snake_case` `{domain}_{entity}_{action}` with base units (`_seconds`, `_bytes`). Counters end in `_total` (added automatically by the client). |
| PY-OBS-09 | MUST NOT | Use unbounded label values (IDs, emails, raw paths). |
| PY-OBS-10 | MUST | Provide `/health/live` (process only) and `/health/ready` (checks DB and critical deps). Neither requires auth, and neither is under `/api`. |
| PY-OBS-11 | SHOULD | Route stdlib `logging` (uvicorn, sqlalchemy) through the same JSON format. |

## Template — `core/middleware.py`

```python
"""Correlation-ID middleware (pure ASGI, so contextvars reach handlers)."""

import uuid
from contextvars import ContextVar

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADER = "x-correlation-id"
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


class CorrelationIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw = dict(scope["headers"]).get(HEADER.encode(), b"").decode()
        cid = raw or uuid.uuid4().hex
        # Each request runs in its own task, so these values don't leak between requests.
        # They are deliberately not reset, so the outer 500 handler can still read them.
        correlation_id_var.set(cid)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=cid)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (HEADER.encode(), cid.encode())]
            await send(message)

        await self.app(scope, receive, send_with_header)
```

## Template — `core/logging.py`

```python
"""structlog configuration."""

import logging
import sys

import structlog


def configure_logging(level: str, *, json: bool) -> None:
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
```

## Template — metrics and health

```python
# core/metrics.py
from prometheus_client import Counter, Histogram

{{FEATURE}}_CREATED = Counter("{{domain}}_{{entity}}_created", "{{Entity}}s created", ["mode"])
DOWNSTREAM_LATENCY = Histogram(
    "{{domain}}_downstream_call_seconds", "Outbound call latency", ["target", "outcome"]
)
```

```python
# core/health.py
from fastapi import APIRouter, Response, status
from sqlalchemy import text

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

```python
# in create_app()
from prometheus_client import make_asgi_app
app.include_router(health_router)
app.mount("/metrics", make_asgi_app())
```

Add `prometheus-client` to runtime dependencies when using these templates.

## Examples

```python
# ❌
log.info(f"Created shipment {shipment.id} for {user.email}")
```

```python
# ✅
log.info("shipment_created", shipment_id=str(shipment.id), mode=shipment.mode)
{{FEATURE}}_CREATED.labels(mode=shipment.mode).inc()
```

## Review checklist

- [ ] PY-OBS-01/02 Event-name logging with fields. No f-strings in log calls.
- [ ] PY-OBS-04 Correlation middleware is installed and the ID is echoed.
- [ ] PY-OBS-06 No PII or secrets in logs.
- [ ] PY-OBS-07 New domain operations are counted and timed.
- [ ] PY-OBS-09 Labels are low-cardinality.
- [ ] PY-OBS-10 Live and ready endpoints exist. Ready checks dependencies.
