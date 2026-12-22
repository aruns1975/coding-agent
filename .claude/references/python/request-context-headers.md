---
id: python/request-context-headers
title: Request Context Headers — the HTTP contract
code: HDR
load_when: adding/changing endpoints or routers, calling other services, reading tenant/user/request ID/source system
related: [python/context-propagation, python/authentication, python/fastapi-api, python/observability]
---

# Request Context Headers — the HTTP contract

The same contract as the Java services (`java25/request-context-headers.md`). Every `/api/**` call
carries four headers. Middleware reads them, checks them against the verified `Caller`, and binds a
`RequestContext` (`context-propagation.md`). **Routers never read them.**

| Header | `RequestContext` field | Meaning | Required | Trusted source | On outbound calls |
|---|---|---|---|---|---|
| `X-Request-Id` | `request_id` | One ID for the whole end-to-end request | No. Generated if missing or malformed; echoed on every response | header | forwarded unchanged |
| `X-Source-System` | `source_system` | The system that made **this** call | **Yes** on `/api/**` (the gateway sets it for external traffic) | header | replaced with **our** service name |
| `X-Tenant-Id` | `tenant_id` | The tenant the call acts for | When the operation is tenant-scoped | `Caller.tenant_id`; header only from service callers | forwarded |
| `X-Requested-By` | `requested_by` | Opaque ID of the principal the call is made for | Always resolved | user: `Caller.subject`; service callers: header, else their client ID | forwarded |

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-HDR-01 | MUST | Use exactly these header names. No aliases (`X-Correlation-Id`, `X-User-Id`, `tenant` query param). |
| PY-HDR-02 | MUST NOT | Declare `Header()` parameters for context headers in route functions, or take tenant/user from a body, path or query param for authorization. Services call `require_tenant_id()`. |
| PY-HDR-03 | MUST | `X-Request-Id`: accept it if it matches `[A-Za-z0-9._:-]{1,64}`, otherwise generate one. Never reject a request because of it. Echo it on every response. |
| PY-HDR-04 | MUST | `X-Source-System` is required on `/api/**` and must match `[a-z][a-z0-9-]{1,63}`. Missing or malformed → `400 VALIDATION_FAILED`. |
| PY-HDR-05 | MUST | Take the tenant from `Caller.tenant_id`. Only service callers may supply `X-Tenant-Id` without one. Header and token disagree → `403 FORBIDDEN`. |
| PY-HDR-06 | MUST | `X-Requested-By` from a user must equal `Caller.subject` (otherwise `403`). From a service it names the end user; if absent, use the service's client ID. |
| PY-HDR-07 | MUST | `tenant_id` must match `[A-Za-z0-9_-]{1,64}`, and `requested_by` must match `[A-Za-z0-9._:-]{1,128}`. Both are opaque IDs, never emails or names. |
| PY-HDR-08 | MUST | Tenant-scoped services call `require_tenant_id()` (`400` if there is none). |
| PY-HDR-09 | MUST | Outbound calls forward request ID, tenant and requested-by, and set `X-Source-System` to our service name (`propagate_context`). |
| PY-HDR-10 | MUST | Messages carry the same four headers. Consumers bind them with `bind_context` (PY-CTX-09). |
| PY-HDR-11 | MUST | The headers are documented once, through the `context_headers` dependency on the API router, not per route. |
| PY-HDR-12 | MUST | Test the four cases: ID generated, ID echoed, missing `X-Source-System` → 400, tenant mismatch → 403. |

## Template — `core/context_middleware.py`

```python
"""Pure-ASGI middlewares that resolve the request context (installed per PY-CTX-03)."""

import re
import uuid

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from {{package}}.common.errors import AppError, ErrorType, problem_response
from {{package}}.core.auth import Caller, current_caller
from {{package}}.core.context import (REQUEST_ID, REQUESTED_BY, SOURCE_SYSTEM, TENANT_ID,
                                      RequestContext, bind_context, current_request_id, set_request_id)

_ID = re.compile(r"[A-Za-z0-9._:-]{1,64}")
_SYSTEM = re.compile(r"[a-z][a-z0-9-]{1,63}")
_TENANT = re.compile(r"[A-Za-z0-9_-]{1,64}")
_PRINCIPAL = re.compile(r"[A-Za-z0-9._:-]{1,128}")


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        raw = Headers(scope=scope).get(REQUEST_ID, "")
        request_id = raw if _ID.fullmatch(raw) else uuid.uuid4().hex          # PY-HDR-03
        # Not reset: the outer 500 handler still needs it, and each request is its own task.
        set_request_id(request_id)

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                header = (REQUEST_ID.lower().encode(), request_id.encode())
                message["headers"] = [*message.get("headers", []), header]
            await send(message)

        await self.app(scope, receive, send_with_id)


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        try:
            ctx = resolve(Headers(scope=scope), current_request_id() or uuid.uuid4().hex, current_caller())
        except AppError as exc:
            await problem_response(exc)(scope, receive, send)               # 400 / 403 as problem+json
            return
        with bind_context(ctx):
            await self.app(scope, receive, send)


def resolve(headers: Headers, request_id: str, caller: Caller | None) -> RequestContext:
    source_system = _header(headers, SOURCE_SYSTEM, _SYSTEM)
    if source_system is None:
        raise AppError(ErrorType.VALIDATION_FAILED, f"{SOURCE_SYSTEM} header is required")
    service = caller is not None and caller.is_service

    claim_tenant = caller.tenant_id if caller else None
    header_tenant = _header(headers, TENANT_ID, _TENANT)
    tenant_conflict = claim_tenant is not None and header_tenant != claim_tenant
    if header_tenant and (tenant_conflict or (claim_tenant is None and not service)):
        raise _forbidden(TENANT_ID)                                          # PY-HDR-05

    subject = (caller.client_id if service else caller.subject) if caller else None
    header_user = _header(headers, REQUESTED_BY, _PRINCIPAL)
    if header_user and not service and header_user != subject:
        raise _forbidden(REQUESTED_BY)                                       # PY-HDR-06

    return RequestContext(request_id, source_system, claim_tenant or header_tenant, header_user or subject)


def _header(headers: Headers, name: str, pattern: re.Pattern[str]) -> str | None:
    value = headers.get(name)
    if not value:
        return None
    if not pattern.fullmatch(value):
        raise AppError(ErrorType.VALIDATION_FAILED, f"{name} header is malformed")
    return value


def _forbidden(header: str) -> AppError:
    return AppError(ErrorType.FORBIDDEN, f"{header} does not match the authenticated caller")
```

## Template — header documentation dependency (PY-HDR-11)

```python
# core/context_middleware.py (continued) — documents the headers; the middleware does the work
def context_headers(
    x_source_system: Annotated[str, Header(alias=SOURCE_SYSTEM, description="Calling system, e.g. order-service")],
    x_request_id: Annotated[str | None, Header(alias=REQUEST_ID, description="End-to-end request ID")] = None,
    x_tenant_id: Annotated[str | None, Header(alias=TENANT_ID, description="Service callers only")] = None,
    x_requested_by: Annotated[str | None, Header(alias=REQUESTED_BY, description="User a service calls for")] = None,
) -> None:
    """No body: exists only so OpenAPI shows the four headers on every /api operation."""

# main.py
app.include_router(api_router, prefix="/api/v1", dependencies=[Depends(require_caller), Depends(context_headers)])
```

## Examples

```python
# ❌ the route reads context headers and trusts them
@router.get("/{shipment_id}")
async def get(shipment_id: UUID, x_tenant_id: Annotated[str, Header()], service: ServiceDep) -> ShipmentResponse:
    return await service.get(x_tenant_id, shipment_id)

# ✅ the route passes resource input; the service reads the verified context
@router.get("/{shipment_id}")
async def get(shipment_id: UUID, service: ServiceDep) -> ShipmentResponse:
    return await service.get(shipment_id)        # service: tenant_id = require_tenant_id()
```

## Review checklist

- [ ] PY-HDR-01/02 Only the four header names. No `Header()` for them in routes.
- [ ] PY-HDR-05/06 Tenant and user come from the `Caller` or a service caller's headers. Mismatches → 403.
- [ ] PY-HDR-08 Tenant-scoped services call `require_tenant_id()`.
- [ ] PY-HDR-09 Every httpx client has `propagate_context`.
- [ ] PY-HDR-12 The four header tests exist.
