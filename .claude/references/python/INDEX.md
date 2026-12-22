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
| [error-handling.md](error-handling.md) | ERR | `AppError` + `ErrorType` with retryability, `is_retryable`, problem+json handlers | any code that can fail |
| [retry.md](retry.md) | RETRY | Step-level `@retryable_step` with backoff, DB transaction as the retry unit, idempotency | calling DB / HTTP / Kafka / cache |
| [operation-events.md](operation-events.md) | EVT | `@publish_outcome` + `EventKey` success/failure/attempt events, listeners | announcing outcomes, audit, notifications |
| [operation-events-infra.md](operation-events-infra.md) | EVTI | One-time machinery: event types, `EventBus`, decorator | new service / changing the machinery |
| [authentication.md](authentication.md) | AUTH | JWT middleware, `Caller`, `require_caller`, `@requires` | new service / auth / permissions |
| [request-context-headers.md](request-context-headers.md) | HDR | Standard headers: `X-Request-Id`, `X-Source-System`, `X-Tenant-Id`, `X-Requested-By`. Trust, formats, outbound | endpoints / outbound calls |
| [context-propagation.md](context-propagation.md) | CTX | `contextvars` request context, middlewares, tasks/threads, consumers | new service / cross-task context |
| [async-concurrency.md](async-concurrency.md) | ASYNC | asyncio, `TaskGroup`, timeouts, blocking calls, `contextvars` | async / parallel work |
| [observability.md](observability.md) | OBS | Standard log fields (same as Java), constant events, outcome logging, metrics, health | always for services |
| [persistence.md](persistence.md) | DB | SQLAlchemy 2.x async, sessions, repositories | database work |
| [../common/integration-testing.md](../common/integration-testing.md) | IT | Standalone `integration-tests/` project: Cucumber JVM + Gherkin, end to end against a running service | acceptance / end-to-end tests |
| [../common/local-development.md](../common/local-development.md) | LOCAL | Docker Compose infra, `.env` / `.env_secret`, app and infra start/stop/restart/status scripts | new service / new dependency / new env var |
| [../common/database-schema.md](../common/database-schema.md) | SQL | Liquibase SQL in `packaging/sql`: types, sequences, tables, indexes, FKs, roles and grants | any schema change |
| [testing.md](testing.md) | TEST | pytest, fixtures, parametrize, API tests, coverage | writing tests |
| [../common/helm-deployment.md](../common/helm-deployment.md) | HELM / ARGO | `packaging/deployment`: layered Helm values per cloud/env, Argo CD Applications, `validate.sh` | deployment / new env or cloud |
| [container-image.md](container-image.md) | IMG | Two-stage Dockerfile: uv build → distroless `python3-debian13:nonroot` | Dockerfile / image change |
| [security.md](security.md) | SEC | Secrets, input validation, authn/z, safe logging, deps | auth / user input / secrets |

## Task → Docs

| Task | Load (in order) |
|---|---|
| Scaffold a new service | language-features, code-style, type-safety, project-structure, packaging-tooling, configuration, authentication, request-context-headers, context-propagation, observability, operation-events-infra, container-image, ../common/helm-deployment, ../common/database-schema, ../common/local-development |
| Add a REST endpoint | type-safety, fastapi-api, request-context-headers, authentication, error-handling, testing |
| Add or change permissions / roles | authentication, security |
| Add a retryable step (DB transaction, HTTP, Kafka, cache) | retry, error-handling, operation-events |
| Publish or react to an operation's outcome | operation-events, async-concurrency |
| Call another service over HTTP | async-concurrency, error-handling, retry, request-context-headers |
| Add a model / query / migration | ../common/database-schema, persistence, type-safety, retry, testing |
| Parallelise / fan-out work | async-concurrency, context-propagation, error-handling |
| Add or change config | configuration, security, ../common/local-development |
| Write end-to-end / acceptance (Cucumber) tests | ../common/integration-testing |
| Write or fix tests only | testing, code-style |
| Code review | code-style, type-safety, then the docs matching the files changed |
| Dependency / build change | packaging-tooling |
| Deploy, add an environment or cloud, change replicas/resources/env vars/secrets | ../common/helm-deployment, configuration |
| Create or change the Dockerfile / image | container-image, packaging-tooling, security |
