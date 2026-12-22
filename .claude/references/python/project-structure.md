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
| PY-PKG-02 | MUST | Top-level subpackages are features (`shipment/`, `carrier/`) plus `core/` (settings, logging, db, app factory) and `common/` (errors, shared types). |
| PY-PKG-03 | MUST | Dependencies flow one way: `router` → `service` → `repository`/`client` → `models`. Services don't import FastAPI. |
| PY-PKG-04 | MUST | Routers only parse input, call one service method and map to a response schema. |
| PY-PKG-05 | MUST NOT | Return ORM models from routers. Map to Pydantic response schemas. |
| PY-PKG-06 | MUST | Build the app in a factory `create_app() -> FastAPI` in `main.py`. No app-level work at import beyond calling the factory. |
| PY-PKG-07 | MUST NOT | Create import cycles between features. Shared types move to `common/`. |
| PY-PKG-08 | SHOULD | The `tests/` tree mirrors `src/` (`tests/unit/...`, `tests/integration/...`). |

## Layout

```
{{service-name}}/
├── pyproject.toml
├── uv.lock
├── packaging/
│   ├── docker/                   ← Dockerfile, Dockerfile.dockerignore, build-image.sh (container-image.md)
│   └── deployment/               ← Helm values per cloud/env + Argo CD applications (common/helm-deployment.md)
├── alembic.ini
├── migrations/                     ← Alembic env + versions/
├── src/{{package}}/
│   ├── __init__.py
│   ├── main.py                     ← create_app(), lifespan
│   ├── core/
│   │   ├── settings.py             ← pydantic-settings
│   │   ├── logging.py              ← structlog setup
│   │   ├── db.py                   ← engine, session factory
│   │   ├── http.py                 ← shared httpx clients
│   │   ├── auth.py                 ← JWT principal dependency
│   │   ├── health.py               ← /health/live, /health/ready
│   │   ├── metrics.py              ← Prometheus metrics
│   │   └── middleware.py           ← correlation-id middleware
│   ├── common/
│   │   ├── errors.py               ← AppError hierarchy + handlers
│   │   └── schemas.py              ← PageResponse, shared models
│   └── shipment/                   ← one package per feature
│       ├── router.py               ← APIRouter
│       ├── schemas.py              ← *Request / *Response (Pydantic)
│       ├── service.py              ← ShipmentService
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

from fastapi import FastAPI

from {{package}}.common.errors import register_error_handlers
from {{package}}.core.db import dispose_engine
from {{package}}.core.http import http_clients
from {{package}}.core.logging import configure_logging
from {{package}}.core.middleware import CorrelationIdMiddleware
from {{package}}.core.settings import get_settings
from {{package}}.{{feature}}.router import router as {{feature}}_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    async with http_clients(app, get_settings()):      # shared httpx clients (async-concurrency.md)
        yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    app = FastAPI(title="{{service-name}}", version=settings.version, lifespan=lifespan)
    app.add_middleware(CorrelationIdMiddleware)
    register_error_handlers(app)
    app.include_router({{feature}}_router, prefix="/api/v1")
    return app


app = create_app()
```

## Review checklist

- [ ] PY-PKG-01 Code is under `src/{{package}}`.
- [ ] PY-PKG-03 `service.py` doesn't import `fastapi`.
- [ ] PY-PKG-05 Routers return schemas, not ORM objects.
- [ ] PY-PKG-07 No cross-feature cycles (`ruff` rule `I` plus a review).
