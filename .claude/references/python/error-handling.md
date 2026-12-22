---
id: python/error-handling
title: Error Handling & Retryability
code: ERR
load_when: raising/catching/translating exceptions, mapping errors to HTTP, deciding whether a failure is retryable
related: [python/retry, python/fastapi-api, python/observability]
---

# Error Handling & Retryability

One exception type, `AppError`, carries a typed `ErrorType`. The `ErrorType` owns the HTTP status,
a stable `code`, and whether the failure is **retryable**: whether the same call can succeed later
with no change to the request. Handlers registered once turn every error into RFC 9457
`application/problem+json`, in the same shape as the Java services. This doc only decides *whether*
a failure is retryable; *how* to retry is in `retry.md`.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-ERR-01 | MUST | Raise `AppError(ErrorType.X, "safe message")` for expected failures. Don't create a new exception class per case, and don't raise `HTTPException` from services. |
| PY-ERR-02 | MUST | `ErrorType` owns the HTTP status, the `code` and the `retryable` flag. Add an enum member, not a mapping elsewhere. |
| PY-ERR-03 | MUST | Register handlers once (`register_error_handlers(app)`). Every error is problem+json with `code`, `retryable` and `requestId`. |
| PY-ERR-04 | MUST | Log unexpected exceptions **once**, at the handler, with the traceback (`log.exception`). Return a generic 500. |
| PY-ERR-05 | MUST NOT | Use bare `except:`, `except Exception: pass`, or log-and-reraise at every layer. |
| PY-ERR-06 | MUST | Chain translated exceptions with `raise AppError(...) from exc`, so the cause is kept in logs. |
| PY-ERR-07 | MUST NOT | Put internal details (SQL, hostnames, tracebacks) in the response `detail`. |
| PY-ERR-08 | MUST | Classify retryability with the table below. Client errors (4xx) are not retryable; the exceptions are 404, 408 and 429 from a **downstream**. A 401 from an expired token is fixed by refreshing the token, not by retrying. |
| PY-ERR-09 | MUST | Decide retryability only through `is_retryable(exc)`. Never inspect status codes or exception types in retry code. |
| PY-ERR-10 | MUST NOT | Swallow `asyncio.CancelledError`. Re-raise it if you catch it. |
| PY-ERR-11 | MUST | Translate other dependency failures (Kafka, Redis, S3) to `AppError` **inside the step that calls them**, with the matching `ErrorType`, using `from exc`. |
| PY-ERR-12 | MUST | Override a type's default retryability only with `retryable=` and a comment that says why. |
| PY-ERR-13 | MUST | A downstream 404 that means "absent" is not an error: return `None` before it becomes one. Only a 404 for something that must exist becomes `DOWNSTREAM_NOT_FOUND`. |

### Retryability classification (PY-ERR-08)

| Failure | `ErrorType` | Retryable |
|---|---|---|
| Our validation, auth, not found, conflict, business rule | `VALIDATION_FAILED` … `BUSINESS_RULE_VIOLATED` | no |
| Downstream 400, 401, 403, 405, 409, 410, 413, 415, 422, 501, 505 | `DOWNSTREAM_REJECTED` | no |
| Downstream 404 for a resource that must exist | `DOWNSTREAM_NOT_FOUND` | yes |
| Downstream 429 | `DOWNSTREAM_THROTTLED` | yes |
| Downstream 408, 504, `httpx.TimeoutException` | `DOWNSTREAM_TIMEOUT` | yes |
| Downstream 500, 502, 503, `httpx.TransportError`, broker or cache down | `DOWNSTREAM_UNAVAILABLE` | yes |
| DB: connection lost or refused, deadlock, serialization failure, lock or statement timeout, stale version | *(SQLAlchemy errors)* | yes |
| DB: integrity violation, bad SQL | *(SQLAlchemy errors)* | no |
| Anything unknown | `INTERNAL` | no |

## Template — `common/errors.py`

```python
"""Application error model, retryability classification and FastAPI handlers."""

from enum import Enum, unique

import httpx
import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm.exc import StaleDataError

from {{package}}.core.context import current_request_id

log = structlog.get_logger(__name__)
PROBLEM_JSON = "application/problem+json"
_TRANSIENT_SQLSTATES = {"40001", "40P01", "55P03", "57014", "08000", "08003", "08006"}


@unique
class ErrorType(Enum):
    #                       status  code                      retryable
    VALIDATION_FAILED      = (400, "VALIDATION_FAILED",      False)
    UNAUTHORIZED           = (401, "UNAUTHORIZED",           False)
    FORBIDDEN              = (403, "FORBIDDEN",              False)
    NOT_FOUND              = (404, "NOT_FOUND",              False)
    CONFLICT               = (409, "CONFLICT",               False)
    BUSINESS_RULE_VIOLATED = (422, "BUSINESS_RULE_VIOLATED", False)
    DOWNSTREAM_REJECTED    = (502, "DOWNSTREAM_REJECTED",    False)
    DOWNSTREAM_NOT_FOUND   = (502, "DOWNSTREAM_NOT_FOUND",   True)
    DOWNSTREAM_THROTTLED   = (503, "DOWNSTREAM_THROTTLED",   True)
    DOWNSTREAM_TIMEOUT     = (504, "DOWNSTREAM_TIMEOUT",     True)
    DOWNSTREAM_UNAVAILABLE = (503, "DOWNSTREAM_UNAVAILABLE", True)
    INTERNAL               = (500, "INTERNAL",               False)

    def __init__(self, status: int, code: str, retryable: bool) -> None:
        self.status = status
        self.code = code
        self.retryable = retryable

    @classmethod
    def for_downstream_status(cls, status: int) -> "ErrorType":
        match status:
            case 404:
                return cls.DOWNSTREAM_NOT_FOUND
            case 429:
                return cls.DOWNSTREAM_THROTTLED
            case 408 | 504:
                return cls.DOWNSTREAM_TIMEOUT
            case 500 | 502 | 503:
                return cls.DOWNSTREAM_UNAVAILABLE
            case _:
                return cls.DOWNSTREAM_REJECTED


class AppError(Exception):
    def __init__(self, type_: ErrorType, message: str, *, retryable: bool | None = None) -> None:
        super().__init__(message)
        self.type = type_
        self.message = message
        self.retryable = type_.retryable if retryable is None else retryable   # PY-ERR-12

    @classmethod
    def not_found(cls, resource: str, resource_id: object) -> "AppError":
        return cls(ErrorType.NOT_FOUND, f"{resource} {resource_id} not found")


def is_retryable(exc: BaseException) -> bool:
    """PY-ERR-09: the only retryability decision in the code base."""
    match exc:
        case AppError():
            return exc.retryable
        case httpx.HTTPStatusError():
            return ErrorType.for_downstream_status(exc.response.status_code).retryable
        case httpx.TransportError() | TimeoutError() | ConnectionError() | StaleDataError():
            return True
        case DBAPIError() if exc.connection_invalidated:
            return True
        case DBAPIError():
            sqlstate = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
            return sqlstate in _TRANSIENT_SQLSTATES        # integrity (23xxx) and syntax errors: no
        case _:
            return False


def _problem(type_: ErrorType, detail: str, retryable: bool, **extra: object) -> JSONResponse:
    body: dict[str, object] = {
        "type": "about:blank", "title": type_.code.replace("_", " ").title(), "status": type_.status,
        "detail": detail, "code": type_.code, "retryable": retryable,
        "requestId": current_request_id(), **extra,
    }
    return JSONResponse(body, status_code=type_.status, media_type=PROBLEM_JSON)


def problem_response(exc: AppError) -> JSONResponse:
    """For middlewares, which run outside the exception handlers (PY-HDR, PY-AUTH)."""
    return _problem(exc.type, exc.message, exc.retryable)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        log.warning("request_failed", code=exc.type.code, retryable=exc.retryable, error=exc.message)
        return _problem(exc.type, exc.message, exc.retryable)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]
        return _problem(ErrorType.VALIDATION_FAILED, "Request validation failed", False, errors=errors)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_exception")                    # PY-ERR-04: once, with traceback
        return _problem(ErrorType.INTERNAL, "An unexpected error occurred", False)
```

## Examples

```python
# ❌ PY-ERR-05/06: swallow details, lose the cause, new exception per case
except Exception as e:
    raise ShipmentDbError("DB error: " + str(e))

# ✅ translate the expected failure (not retryable), chain it, let the rest reach the handler
except IntegrityError as exc:
    raise AppError(ErrorType.CONFLICT, "Shipment reference already exists") from exc

# ✅ PY-ERR-11: non-HTTP dependency, translated inside the step
except KafkaTimeoutError as exc:
    raise AppError(ErrorType.DOWNSTREAM_TIMEOUT, "Kafka send timed out") from exc
```

## Review checklist

- [ ] PY-ERR-01 No new exception classes for business cases. Services raise `AppError`.
- [ ] PY-ERR-02/08 New `ErrorType` members declare `retryable` and match the table.
- [ ] PY-ERR-03 Error responses are problem+json with `code`, `retryable` and `requestId`.
- [ ] PY-ERR-05/06 No bare or empty `except`. Translations use `from exc`.
- [ ] PY-ERR-09 No status or exception-type checks in retry code.
- [ ] PY-ERR-10 `CancelledError` is never swallowed.
