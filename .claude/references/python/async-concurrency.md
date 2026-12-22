---
id: python/async-concurrency
title: Async & Concurrency
code: ASYNC
load_when: writing async code, fan-out calls, background tasks, timeouts, calling blocking libraries
related: [python/error-handling, python/observability]
---

# Async & Concurrency

Services are asyncio end to end. Concurrency is **structured**: tasks are created inside a
`TaskGroup` so none outlive their scope. Every wait has a timeout, and concurrency against
downstreams is bounded.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-ASYNC-01 | MUST | Use `asyncio.TaskGroup` for concurrent work. Don't use bare `asyncio.create_task` without keeping and awaiting the task. |
| PY-ASYNC-02 | MUST | Wrap every external wait in a timeout: `async with asyncio.timeout(s):`, or a client-level timeout (httpx, DB). |
| PY-ASYNC-03 | MUST | Bound fan-out to downstreams with `asyncio.Semaphore`. |
| PY-ASYNC-04 | MUST NOT | Call blocking I/O (`requests`, `time.sleep`, sync DB drivers, large file reads) in `async def`. Use async libs or `await asyncio.to_thread(fn, …)`. |
| PY-ASYNC-05 | MUST | Handle `TaskGroup` failures with `except*` (they arrive as an `ExceptionGroup`) and map them to one `AppError`. |
| PY-ASYNC-06 | MUST | Use `contextvars` for request-scoped data (correlation ID). Tasks and `to_thread` copy the context automatically. |
| PY-ASYNC-07 | MUST | Share one `httpx.AsyncClient` per downstream, created in `lifespan` and closed on shutdown. |
| PY-ASYNC-08 | MUST NOT | Use FastAPI `BackgroundTasks` for work that must not be lost. Use a durable queue (Kafka, Celery, etc.). |
| PY-ASYNC-09 | MUST | Re-raise `asyncio.CancelledError`. Cleanup goes in `finally`. |
| PY-ASYNC-10 | SHOULD | Use CPU-bound parallelism (`ProcessPoolExecutor`) only outside request paths. |

## Examples

### PY-ASYNC-01/02/05 — Fan-out with TaskGroup

```python
async def load_view(shipment_id: str) -> ShipmentView:
    try:
        async with asyncio.timeout(2.0):
            async with asyncio.TaskGroup() as tg:
                shipment_t = tg.create_task(shipments.get(shipment_id))
                events_t = tg.create_task(tracking.events(shipment_id))
    except* (TimeoutError, httpx.TransportError) as eg:
        raise DownstreamUnavailableError("Could not load shipment view") from eg
    return ShipmentView(shipment=shipment_t.result(), events=events_t.result())
```

If either task fails, the `TaskGroup` cancels the other one and raises an `ExceptionGroup`.

### PY-ASYNC-03 — Bounded concurrency

```python
async def quote_all(carriers: Sequence[Carrier], lane: Lane, limit: int = 8) -> list[Quote]:
    sem = asyncio.Semaphore(limit)

    async def one(c: Carrier) -> Quote:
        async with sem:
            return await quote_client.quote(c.id, lane)

    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(one(c)) for c in carriers]
    return [t.result() for t in tasks]      # order preserved
```

### PY-ASYNC-04 — Blocking calls

```python
# ❌
async def render(doc: Doc) -> bytes:
    return pdf_lib.render(doc)               # CPU/blocking, stalls the event loop
```

```python
# ✅
async def render(doc: Doc) -> bytes:
    return await asyncio.to_thread(pdf_lib.render, doc)
```

## Template — shared HTTP client in lifespan

```python
# core/http.py
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Request

from {{package}}.core.middleware import correlation_id_var
from {{package}}.core.settings import Settings


async def _propagate_context(request: httpx.Request) -> None:
    request.headers["X-Correlation-Id"] = correlation_id_var.get()


def build_client(base_url: str, timeout_s: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=base_url,
        timeout=httpx.Timeout(timeout_s, connect=2.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        event_hooks={"request": [_propagate_context]},
    )


@asynccontextmanager
async def http_clients(app: FastAPI, settings: Settings) -> AsyncIterator[None]:
    """Open shared clients for the app's lifetime. Entered from main.lifespan."""
    cfg = settings.{{downstream}}
    async with build_client(str(cfg.base_url), cfg.timeout_seconds) as client:
        app.state.{{downstream}}_http = client
        yield


def get_{{downstream}}_http(request: Request) -> httpx.AsyncClient:
    client: httpx.AsyncClient = request.app.state.{{downstream}}_http
    return client


{{Downstream}}HttpDep = Annotated[httpx.AsyncClient, Depends(get_{{downstream}}_http)]
```

## Review checklist

- [ ] PY-ASYNC-01 No orphaned `create_task`.
- [ ] PY-ASYNC-02 Every external call has a timeout.
- [ ] PY-ASYNC-03 Fan-out is bounded.
- [ ] PY-ASYNC-04 No blocking calls inside `async def` (ruff `ASYNC` rules pass).
- [ ] PY-ASYNC-07 HTTP clients are shared and closed in lifespan.
- [ ] PY-ASYNC-09 `CancelledError` is not swallowed.
