---
id: python/authentication
title: Authentication & Caller
code: AUTH
load_when: scaffolding a service, securing endpoints, authorising service methods, reading who the caller is
related: [python/security, python/request-context-headers, python/context-propagation, python/configuration]
---

# Authentication & Caller

Bearer JWTs are verified once per request by `AuthenticationMiddleware` (pure ASGI). It checks the
signature against the issuer's JWKS, plus `exp`, `iss`, `aud` and an allow-listed `alg`, and turns the
token into a typed `Caller` held in a `ContextVar`: the Python counterpart of the Java
`CallerAuthentication` (`java25/authentication.md`). Routes require a caller through one router-level
dependency. Services authorise with the `@requires(...)` decorator.

```
request ─▶ RequestIdMiddleware ─▶ AuthenticationMiddleware ─▶ RequestContextMiddleware ─▶ route
                                   Bearer → JwtVerifier          headers checked against Caller
                                   → Caller in ContextVar
           router dependency require_caller → 401 if no Caller · service @requires(role=…) → 403
```

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-AUTH-01 | MUST | Verify tokens only in `AuthenticationMiddleware` via `JwtVerifier`. No route or service decodes a JWT itself. |
| PY-AUTH-02 | MUST | Verify signature (JWKS), `exp`, `iss`, `aud`, required claims, and `alg` from an allow-list (`RS256`). Never `verify_signature=False`. |
| PY-AUTH-03 | MUST | Turn every token into a `Caller` (type, subject, client ID, tenant, roles, scopes). Claim names come from `AuthSettings`, never literals. |
| PY-AUTH-04 | MUST | A caller is `SERVICE` when its scopes contain `AuthSettings.service_scope`, otherwise `USER`. |
| PY-AUTH-05 | MUST | Mount every `/api` router with `dependencies=[Depends(require_caller)]`. Health and metrics stay public. |
| PY-AUTH-06 | MUST | Authorise business rules in services with `@requires(role=…)` or `@requires(scope=…)`. Route-level auth alone is not enough. |
| PY-AUTH-07 | MUST NOT | Read the `Authorization` header or `Caller` in feature code. Use `require_tenant_id()` and `@requires`. Only `core/` touches them. |
| PY-AUTH-08 | MUST | Fetch JWKS off the event loop (`asyncio.to_thread`) and cache the keys (`PyJWKClient(cache_keys=True)`). |
| PY-AUTH-09 | MUST | Invalid or expired token → `401` problem+json with `WWW-Authenticate: Bearer`. Missing role/scope → `403`. |
| PY-AUTH-10 | MUST NOT | Log tokens or raw claims. Only `requestedBy`/`tenantId` reach the logs (via context). |
| PY-AUTH-11 | MUST | Tests use a fake `TokenVerifier` that returns fixed `Caller`s. Test each `@requires` rule (allowed and denied) and the verifier's claim mapping. |

## Template — `core/auth.py`

```python
"""Authentication: JWT → Caller (ContextVar), route dependency and service authorisation."""

import asyncio
import functools
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from enum import StrEnum
from typing import ParamSpec, Protocol, TypeVar

import jwt
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from {{package}}.common.errors import AppError, ErrorType, problem_response
from {{package}}.core.settings import AuthSettings


class CallerType(StrEnum):
    USER = "user"
    SERVICE = "service"


@dataclass(frozen=True, slots=True)
class Caller:
    type: CallerType
    subject: str
    client_id: str
    tenant_id: str | None
    roles: frozenset[str]
    scopes: frozenset[str]

    @property
    def is_service(self) -> bool:
        return self.type is CallerType.SERVICE


_caller: ContextVar[Caller | None] = ContextVar("caller", default=None)
P = ParamSpec("P")   # module-level: a decorator *factory* can't use PEP 695 params here
R = TypeVar("R")


def current_caller() -> Caller | None:
    return _caller.get()


class TokenVerifier(Protocol):
    async def verify(self, token: str) -> Caller: ...


class JwtVerifier:
    def __init__(self, settings: AuthSettings) -> None:
        self._s = settings
        self._jwks = jwt.PyJWKClient(str(settings.jwks_url), cache_keys=True)

    async def verify(self, token: str) -> Caller:
        key = await asyncio.to_thread(self._jwks.get_signing_key_from_jwt, token)   # PY-AUTH-08
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=self._s.audience,
                            issuer=str(self._s.issuer), options={"require": ["exp", "iss", "aud", "sub"]})
        scopes = frozenset(str(claims.get("scope", "")).split())
        return Caller(
            type=CallerType.SERVICE if self._s.service_scope in scopes else CallerType.USER,
            subject=claims["sub"],
            client_id=claims.get(self._s.client_id_claim) or claims["sub"],
            tenant_id=claims.get(self._s.tenant_claim),
            roles=frozenset(claims.get(self._s.roles_claim, [])),
            scopes=scopes,
        )


class AuthenticationMiddleware:
    def __init__(self, app: ASGIApp, verifier: TokenVerifier) -> None:
        self.app, self.verifier = app, verifier

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        header = Headers(scope=scope).get("authorization") if scope["type"] == "http" else None
        if header is None:
            await self.app(scope, receive, send)          # anonymous; require_caller rejects on /api
            return
        scheme, _, token = header.partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise jwt.InvalidTokenError("not a bearer token")
            caller = await self.verifier.verify(token)
        except (jwt.PyJWTError, jwt.PyJWKClientError):
            response = problem_response(AppError(ErrorType.UNAUTHORIZED, "Invalid or expired token"))
            response.headers["WWW-Authenticate"] = "Bearer"
            await response(scope, receive, send)
            return
        _caller.set(caller)
        await self.app(scope, receive, send)


def require_caller() -> Caller:
    """Router-level dependency (PY-AUTH-05)."""
    if (caller := _caller.get()) is None:
        raise AppError(ErrorType.UNAUTHORIZED, "Authentication required")
    return caller


def requires(*, role: str | None = None, scope: str | None = None
             ) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Service-method authorisation (PY-AUTH-06), the counterpart of @PreAuthorize."""
    def decorate(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            caller = _caller.get()
            missing_role = caller is None or (role is not None and role not in caller.roles)
            missing_scope = caller is None or (scope is not None and scope not in caller.scopes)
            if missing_role or missing_scope:
                raise AppError(ErrorType.FORBIDDEN, "Access denied")
            return await fn(*args, **kwargs)
        return wrapper
    return decorate
```

Install it in `create_app()` between the request-ID and request-context middlewares (PY-CTX-03; see the
`main.py` template in `project-structure.md`).

## Example — authorise in the service

```python
# ❌ feature code decodes the token
claims = jwt.decode(request.headers["authorization"][7:], options={"verify_signature": False})

# ✅
class TransferService:
    @requires(role="PAYMENTS_ADMIN")
    async def transfer_fund(self, command: TransferCommand) -> TransferReceipt:
        tenant_id = require_tenant_id()
        ...
```

## Template — test verifier (PY-AUTH-11)

```python
class FakeVerifier:
    def __init__(self, callers: dict[str, Caller]) -> None:
        self._callers = callers

    async def verify(self, token: str) -> Caller:
        try:
            return self._callers[token]
        except KeyError:
            raise jwt.InvalidTokenError(token) from None

ADMIN = Caller(CallerType.USER, "u-1", "u-1", "acme", frozenset({"PAYMENTS_ADMIN"}), frozenset())
app = create_app(verifier=FakeVerifier({"admin": ADMIN}))     # header: Authorization: Bearer admin
```

## Review checklist

- [ ] PY-AUTH-01/02 Only `JwtVerifier` decodes tokens. `alg`, `aud`, `iss`, `exp` are verified.
- [ ] PY-AUTH-05/06/07 `/api` routers depend on `require_caller`. Permissions use `@requires`. Feature code doesn't touch tokens or `Caller`.
- [ ] PY-AUTH-09 401/403 come back as problem+json.
- [ ] PY-AUTH-11 Verifier and `@requires` tests exist.
