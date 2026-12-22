---
id: python/context-propagation
title: Request Context Propagation (contextvars)
code: CTX
load_when: scaffolding a service, reading request ID/tenant/user/source system, running work in tasks/threads, calling downstreams, consuming messages
related: [python/request-context-headers, python/authentication, python/async-concurrency, python/observability]
---

# Request Context Propagation (contextvars)

Request-scoped data is an immutable `RequestContext` (`request_id`, `source_system`, `tenant_id`,
`requested_by`) held in a `ContextVar` for the duration of the request. The header contract (names,
formats, trust) is in `request-context-headers.md`. Context travels four ways, and none of them is
the developer's job:

| Boundary | Mechanism |
|---|---|
| Inbound HTTP, before auth | `RequestIdMiddleware`: resolves `X-Request-Id`, binds it to logs, echoes it |
| Inbound HTTP, after auth | `RequestContextMiddleware`: resolves the full context against the verified `Caller` |
| Coroutine → task / thread | automatic: `TaskGroup.create_task`, `asyncio.create_task` and `asyncio.to_thread` copy the context |
| Service → downstream HTTP | `propagate_context` httpx event hook sets the four headers |

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-CTX-01 | MUST | Represent context as the frozen `RequestContext` dataclass. Only `core/context.py` touches the `ContextVar`s. |
| PY-CTX-02 | MUST | Read context only through `current_context()`, `require_context()` and `require_tenant_id()`. |
| PY-CTX-03 | MUST | Install the middlewares in this order, outermost first: `RequestIdMiddleware` → `AuthenticationMiddleware` → `RequestContextMiddleware`. They are pure ASGI, so contextvars reach the handlers. |
| PY-CTX-04 | MUST | Run concurrent or blocking work with `TaskGroup`/`create_task`/`asyncio.to_thread`, which copy the context. |
| PY-CTX-05 | MUST NOT | Use `loop.run_in_executor` or a raw `ThreadPoolExecutor.submit`. They do **not** copy contextvars, so context and log fields are lost. |
| PY-CTX-06 | MUST | Add `propagate_context` as a request event hook on every `httpx.AsyncClient` (PY-HDR-09). |
| PY-CTX-07 | MUST | Bind context fields to structlog contextvars (`requestId`, `sourceSystem`, `tenantId`, `requestedBy`) in the middlewares. Never bind them by hand elsewhere. |
| PY-CTX-08 | MUST NOT | Use module-level globals or `threading.local` for request data. |
| PY-CTX-09 | MUST | Consumers and scheduled jobs wrap each message or run in `with bind_context(RequestContext(...)):`, with `source_system` = our service name. |

## Template — `core/context.py`

```python
"""Request context: the one place that owns the ContextVars."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx
import structlog

REQUEST_ID, SOURCE_SYSTEM = "X-Request-Id", "X-Source-System"
TENANT_ID, REQUESTED_BY = "X-Tenant-Id", "X-Requested-By"


@dataclass(frozen=True, slots=True)
class RequestContext:
    request_id: str
    source_system: str
    tenant_id: str | None = None
    requested_by: str | None = None


_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_context: ContextVar[RequestContext | None] = ContextVar("request_context", default=None)


def current_request_id() -> str | None:
    return _request_id.get()


def current_context() -> RequestContext | None:
    return _context.get()


def require_context() -> RequestContext:
    ctx = _context.get()
    if ctx is None:
        raise RuntimeError("No RequestContext bound")
    return ctx


def require_tenant_id() -> str:
    """PY-HDR-08: tenant-scoped services call this."""
    from {{package}}.common.errors import AppError, ErrorType   # local import: errors imports this module

    ctx = _context.get()
    if ctx is None or ctx.tenant_id is None:
        raise AppError(ErrorType.VALIDATION_FAILED, "Tenant is required (token claim or X-Tenant-Id)")
    return ctx.tenant_id


def set_request_id(request_id: str) -> None:
    _request_id.set(request_id)
    structlog.contextvars.bind_contextvars(requestId=request_id)


@contextmanager
def bind_context(ctx: RequestContext) -> Iterator[RequestContext]:
    """Binds ctx (and its log fields) for the block. Used by the middleware, consumers and jobs."""
    token, id_token = _context.set(ctx), _request_id.set(ctx.request_id)
    fields = {"requestId": ctx.request_id, "sourceSystem": ctx.source_system,
              "tenantId": ctx.tenant_id, "requestedBy": ctx.requested_by}
    with structlog.contextvars.bound_contextvars(**{k: v for k, v in fields.items() if v is not None}):
        try:
            yield ctx
        finally:
            _context.reset(token)
            _request_id.reset(id_token)


async def propagate_context(request: httpx.Request) -> None:
    """httpx request hook (PY-CTX-06): we are the caller now, so the source system is ours."""
    from {{package}}.core.settings import get_settings

    request.headers[SOURCE_SYSTEM] = get_settings().service_name
    if (ctx := _context.get()) is not None:
        request.headers[REQUEST_ID] = ctx.request_id
        if ctx.tenant_id:
            request.headers[TENANT_ID] = ctx.tenant_id
        if ctx.requested_by:
            request.headers[REQUESTED_BY] = ctx.requested_by
```

The middlewares are in `request-context-headers.md` (`core/context_middleware.py`).

## Examples

```python
# ❌ PY-CTX-05: the executor thread sees no context, so logs lose requestId/tenantId
loop = asyncio.get_running_loop()
await loop.run_in_executor(None, render_pdf, doc)

# ✅ to_thread copies the context
await asyncio.to_thread(render_pdf, doc)
```

```python
# ✅ PY-CTX-09: a Kafka consumer binds context from the message headers
with bind_context(RequestContext(
        request_id=headers.get(REQUEST_ID) or uuid.uuid4().hex,
        source_system=settings.service_name,
        tenant_id=headers.get(TENANT_ID), requested_by=headers.get(REQUESTED_BY))):
    await service.handle(event)
```

## Review checklist

- [ ] PY-CTX-01/02 Only `core/context.py` touches the ContextVars. Callers use the accessors.
- [ ] PY-CTX-03 Middleware order is RequestId → Authentication → RequestContext.
- [ ] PY-CTX-05 No `run_in_executor` or raw executor submits.
- [ ] PY-CTX-06 Every httpx client has the `propagate_context` hook.
- [ ] PY-CTX-09 Consumers and jobs bind a context.
