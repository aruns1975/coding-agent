---
id: python/project-structure
title: Project Structure & Layering
code: PKG
load_when: scaffolding a service, adding a feature, or moving modules
related: [python/packaging-tooling, python/fastapi-api]
---

# Project Structure & Layering

`src/` layout, packaged by **feature**. Each feature owns its router, schemas, service, models and
repository. Cross-cutting infrastructure lives in `core/` and `common/`.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-PKG-01 | MUST | Use the `src/` layout (`src/{{package}}/…`) so tests run against the installed package. |
| PY-PKG-02 | MUST | Top-level subpackages are features (`shipment/`, `carrier/`) plus `core/` (settings, logging, db, context, auth) and `common/` (errors, events, retry, shared types). |
| PY-PKG-03 | MUST | Dependencies flow one way: `router` → `service` → `steps` → `repository`/`client` → `models`. Services and steps don't import FastAPI. |
| PY-PKG-04 | MUST | Routers only parse input, call one service method and map to a response schema. |
| PY-PKG-05 | MUST NOT | Return ORM models from routers. Map to Pydantic response schemas. |
| PY-PKG-06 | MUST | Build the app in a factory `create_app() -> FastAPI` in `main.py`. No app-level work at import beyond calling the factory. |
| PY-PKG-07 | MUST NOT | Create import cycles between features. Shared types move to `common/`. |
| PY-PKG-08 | SHOULD | The `tests/` tree mirrors `src/` (`tests/unit/...`, `tests/integration/...`). |

## Layout

```
{{service-name}}/
├── pyproject.toml
├── .env / .env_secret.example   ← local variables; .env_secret is git-ignored (common/local-development.md)
├── local/                       ← docker-compose.yml for local infra
├── scripts/                     ← app/ and infra/ start, stop, restart, status
├── uv.lock
├── packaging/
│   ├── docker/                   ← Dockerfile, Dockerfile.dockerignore, build-image.sh (container-image.md)
│   ├── deployment/               ← Helm values per cloud/env + Argo CD applications (common/helm-deployment.md)
│   └── sql/                      ← Liquibase SQL: admin/ (roles, schema) and owner/ (types … FKs) (common/database-schema.md)
├── src/{{package}}/
│   ├── __init__.py
│   ├── main.py                     ← create_app(), lifespan
│   ├── core/
│   │   ├── settings.py             ← pydantic-settings
│   │   ├── logging.py              ← structlog setup
│   │   ├── db.py                   ← engine, session factory
│   │   ├── http.py                 ← shared httpx clients (+ propagate_context hook)
│   │   ├── context.py              ← RequestContext, ContextVars, bind_context (context-propagation.md)
│   │   ├── context_middleware.py   ← RequestId/RequestContext middlewares (request-context-headers.md)
│   │   ├── auth.py                 ← Caller, JwtVerifier, middleware, @requires (authentication.md)
│   │   ├── health.py               ← /health/live, /health/ready
│   │   └── metrics.py              ← Prometheus metrics
│   ├── common/
│   │   ├── errors.py               ← AppError + ErrorType, is_retryable, handlers (error-handling.md)
│   │   ├── events.py               ← @publish_outcome, EventKey, EventBus (operation-events-infra.md)
│   │   ├── outcome_logging.py      ← one log line per outcome (observability.md)
│   │   ├── retry.py                ← @retryable_step + policies (retry.md)
│   │   └── schemas.py              ← PageResponse, shared models
│   └── shipment/                   ← one package per feature
│       ├── router.py               ← APIRouter
│       ├── schemas.py              ← *Request / *Response (Pydantic)
│       ├── service.py              ← ShipmentService (use cases, @publish_outcome, @requires)
│       ├── steps.py                ← retryable steps: one DB transaction or one external call
│       ├── listeners.py            ← @bus.listener functions (optional)
│       ├── models.py               ← SQLAlchemy ORM models
│       ├── repository.py           ← ShipmentRepository
│       ├── clients.py              ← outbound HTTP clients (optional)
│       └── dependencies.py         ← FastAPI Depends providers
└── tests/
    ├── conftest.py
    ├── unit/shipment/test_service.py
    └── integration/shipment/test_router.py
```

## Template — app factory (`main.py`)

```python
"""Application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from prometheus_client import make_asgi_app

import {{package}}.common.outcome_logging  # noqa: F401  registers the outcome logger
from {{package}}.common.errors import register_error_handlers
from {{package}}.common.events import bus
from {{package}}.core.auth import AuthenticationMiddleware, JwtVerifier, TokenVerifier, require_caller
from {{package}}.core.context_middleware import RequestContextMiddleware, RequestIdMiddleware, context_headers
from {{package}}.core.db import dispose_engine
from {{package}}.core.health import router as health_router
from {{package}}.core.http import http_clients
from {{package}}.core.logging import configure_logging
from {{package}}.core.settings import get_settings
from {{package}}.{{feature}}.router import router as {{feature}}_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with http_clients(app, get_settings()):      # shared httpx clients (async-concurrency.md)
        yield
    await bus.drain()                                  # PY-EVTI-03: finish background listeners
    await dispose_engine()


def create_app(verifier: TokenVerifier | None = None) -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json, service=settings.service_name,
                      version=settings.version, environment=settings.environment)
    app = FastAPI(title="{{service-name}}", version=settings.version, lifespan=lifespan)
    # PY-CTX-03: the last added is outermost → RequestId → Authentication → RequestContext
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(AuthenticationMiddleware, verifier=verifier or JwtVerifier(settings.auth))
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    api = [Depends(require_caller), Depends(context_headers)]                 # PY-AUTH-05, PY-HDR-11
    app.include_router({{feature}}_router, prefix="/api/v1", dependencies=api)
    app.include_router(health_router)
    app.mount("/metrics", make_asgi_app())
    return app


app = create_app()
```

## Review checklist

- [ ] PY-PKG-01 Code is under `src/{{package}}`.
- [ ] PY-PKG-03 `service.py` doesn't import `fastapi`.
- [ ] PY-PKG-05 Routers return schemas, not ORM objects.
- [ ] PY-PKG-07 No cross-feature cycles (`ruff` rule `I` plus a review).
