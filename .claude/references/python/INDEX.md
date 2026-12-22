---
id: python/INDEX
title: Python Standards — Index
---

# Python Standards — Index

**Baseline:** Python 3.13 (the distroless runtime, PY-IMG-15) · FastAPI · Pydantic v2 · SQLAlchemy 2.x · uv · ruff · mypy (strict) · pytest.

## Documents

| Doc | Code | One-line scope | Load |
|---|---|---|---|
| [language-features.md](language-features.md) | LANG | 3.12+ idioms: type params, `match`, dataclasses, enums, f-strings | always |
| [code-style.md](code-style.md) | STYLE | Naming, imports, docstrings, immutability, ruff rules | always |
| [type-safety.md](type-safety.md) | TYPE | Type hints, mypy strict, `Protocol`, `Any` policy | always |
| [project-structure.md](project-structure.md) | PKG | `src/` layout, layering, module size | new service / new feature |
| [packaging-tooling.md](packaging-tooling.md) | TOOL | `pyproject.toml`, uv, ruff/mypy/pytest config, lockfile | build / dependency change |
| [configuration.md](configuration.md) | CFG | `pydantic-settings`, env vars, secrets | config change |
| [fastapi-api.md](fastapi-api.md) | API | Routers, schemas, `Annotated` deps, lifespan, status codes | HTTP endpoints |
| [error-handling.md](error-handling.md) | ERR | Exception hierarchy, handlers, problem+json, retries | any code that can fail |
| [async-concurrency.md](async-concurrency.md) | ASYNC | asyncio, `TaskGroup`, timeouts, blocking calls, `contextvars` | async / parallel work |
| [observability.md](observability.md) | OBS | structlog, correlation IDs, metrics, health | always for services |
| [persistence.md](persistence.md) | DB | SQLAlchemy 2.x async, sessions, Alembic | database work |
| [testing.md](testing.md) | TEST | pytest, fixtures, parametrize, API tests, coverage | writing tests |
| [../common/helm-deployment.md](../common/helm-deployment.md) | HELM / ARGO | `packaging/deployment`: layered Helm values per cloud/env, Argo CD Applications, `validate.sh` | deployment / new env or cloud |
| [container-image.md](container-image.md) | IMG | Two-stage Dockerfile: uv build → distroless `python3-debian13:nonroot` | Dockerfile / image change |
| [security.md](security.md) | SEC | Secrets, input validation, authn/z, safe logging, deps | auth / user input / secrets |

## Task → Docs

| Task | Load (in order) |
|---|---|
| Scaffold a new service | language-features, code-style, type-safety, project-structure, packaging-tooling, configuration, observability, container-image, ../common/helm-deployment |
| Add a REST endpoint | type-safety, fastapi-api, error-handling, testing |
| Call another service over HTTP | async-concurrency, error-handling, observability |
| Add a model / query / migration | persistence, type-safety, testing |
| Parallelise / fan-out work | async-concurrency, error-handling |
| Add or change config | configuration, security |
| Write or fix tests only | testing, code-style |
| Code review | code-style, type-safety, then the docs matching the files changed |
| Dependency / build change | packaging-tooling |
| Deploy, add an environment or cloud, change replicas/resources/env vars/secrets | ../common/helm-deployment, configuration |
| Create or change the Dockerfile / image | container-image, packaging-tooling, security |
