---
id: python/error-handling
title: Error Handling & Retries
code: ERR
load_when: raising/catching exceptions, mapping errors to HTTP, adding retries
related: [python/fastapi-api, python/observability, python/async-concurrency]
---

# Error Handling & Retries

A small `AppError` hierarchy carries an HTTP status and a stable `code`. Handlers registered in
one place turn every error into RFC 9457 `application/problem+json`. Retries use `tenacity` and
apply only to transient failures of idempotent operations.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-ERR-01 | MUST | Raise subclasses of `AppError` for expected failures (`NotFoundError`, `ConflictError`, …). Don't raise `HTTPException` from services. |
| PY-ERR-02 | MUST | Each `AppError` subclass defines `status_code` and `code` as class variables. The client-facing message is safe to show. |
| PY-ERR-03 | MUST | Register handlers once (`register_error_handlers(app)`) for `AppError`, `RequestValidationError` and `Exception`. All return problem+json with `code` and `correlation_id`. |
| PY-ERR-04 | MUST | Log unexpected exceptions **once** at the handler, with the traceback (`log.exception`). Return a generic 500. |
| PY-ERR-05 | MUST NOT | Use bare `except:`, `except Exception: pass`, or log-and-reraise at every layer. |
| PY-ERR-06 | MUST | Chain translated exceptions with `raise NewError(...) from exc` so the cause is kept in logs. |
| PY-ERR-07 | MUST NOT | Put internal details (SQL, hostnames, tracebacks) in the response `detail`. |
| PY-ERR-08 | MUST | Retry only idempotent calls on transient errors (timeouts, connection errors, 502/503/504, 429) using `tenacity` with a capped attempt count, exponential backoff and jitter. |
| PY-ERR-09 | MUST NOT | Retry 4xx (except 429), validation errors, or non-idempotent writes without an idempotency key. |
| PY-ERR-10 | MUST NOT | Swallow `asyncio.CancelledError`. Re-raise it if you catch it. |

## Template — `common/errors.py`

```python
"""Application error model and FastAPI handlers."""

from typing import ClassVar

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from {{package}}.core.middleware import correlation_id_var

log = structlog.get_logger(__name__)
PROBLEM_JSON = "application/problem+json"


class AppError(Exception):
    status_code: ClassVar[int] = status.HTTP_500_INTERNAL_SERVER_ERROR
    code: ClassVar[str] = "INTERNAL"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"

    def __init__(self, resource: str, resource_id: object) -> None:
        super().__init__(f"{resource} {resource_id} not found")


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"


class DownstreamUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "DOWNSTREAM_UNAVAILABLE"


def _problem(status_code: int, code: str, detail: str, **extra: object) -> JSONResponse:
    body: dict[str, object] = {
        "type": "about:blank",
        "title": code.replace("_", " ").title(),
        "status": status_code,
        "detail": detail,
        "code": code,
        "correlation_id": correlation_id_var.get(),
        **extra,
    }
    return JSONResponse(body, status_code=status_code, media_type=PROBLEM_JSON)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        log.warning("request_failed", code=exc.code, message=exc.message)
        return _problem(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        return _problem(422, "VALIDATION_FAILED", "Request validation failed", errors=errors)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_exception")                    # PY-ERR-04: once, with traceback
        return _problem(500, "INTERNAL", "An unexpected error occurred")
```

## Examples

### PY-ERR-05/06 — Translate, chain, don't swallow

```python
# ❌
try:
    await session.commit()
except Exception as e:
    log.error(f"db error {e}")
    raise Exception("DB error: " + str(e))
```

```python
# ✅
try:
    await session.commit()
except IntegrityError as exc:
    raise ConflictError("Shipment reference already exists") from exc
```

### PY-ERR-08 — Retry with tenacity

```python
import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential_jitter

_RETRYABLE_STATUS = {429, 502, 503, 504}


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):            # timeouts, connection errors
        return True
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in _RETRYABLE_STATUS


@retry(
    retry=retry_if_exception(_is_transient),
    stop=stop_after_attempt(4),                           # 1 try + 3 retries
    wait=wait_exponential_jitter(initial=0.2, max=2.0),
    reraise=True,
)
async def fetch_quote(client: httpx.AsyncClient, lane_id: str) -> Quote:
    resp = await client.get(f"/api/v1/quotes/{lane_id}")
    resp.raise_for_status()
    return Quote.model_validate_json(resp.content)       # PY-TYPE-05: parse at the boundary
```

## Review checklist

- [ ] PY-ERR-01 Services raise `AppError` subclasses, not `HTTPException`.
- [ ] PY-ERR-03 All error responses are problem+json with `code`.
- [ ] PY-ERR-05 No bare or empty `except`.
- [ ] PY-ERR-06 Translations use `from exc`.
- [ ] PY-ERR-08/09 Retries are bounded, use jitter, and cover only transient + idempotent operations.
- [ ] PY-ERR-10 `CancelledError` is never swallowed.
