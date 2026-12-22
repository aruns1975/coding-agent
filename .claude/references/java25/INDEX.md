---
id: java25/INDEX
title: Java 25 Standards — Index
---

# Java 25 Standards — Index

**Baseline:** Java 25 (LTS) · Spring Boot 4.x (Spring Framework 7, Jakarta EE 11) · Maven · JUnit 5.
Preview features (`--enable-preview`) are **not** allowed in production code unless a doc says otherwise.

## Documents

| Doc | Code | One-line scope | Load |
|---|---|---|---|
| [language-features.md](language-features.md) | LANG | Records, sealed types, pattern matching, switch, `_`, flexible constructors | always |
| [code-style.md](code-style.md) | STYLE | Naming, immutability, null handling, Lombok usage | always |
| [project-structure.md](project-structure.md) | PKG | Package-by-feature layout, layering, class size | new service / new feature |
| [maven-build.md](maven-build.md) | MVN | pom layout, plugins, Spotless, JaCoCo, dependency rules | build / dependency change |
| [configuration.md](configuration.md) | CFG | `application.yaml`, env vars, `@ConfigurationProperties` records | config change |
| [rest-api.md](rest-api.md) | API | Controllers, DTO records, validation, status codes, versioning | HTTP endpoints |
| [error-handling.md](error-handling.md) | ERR | Exception model, `ErrorType` with retryability, `ProblemDetail`, global handler | any code that can fail |
| [retry.md](retry.md) | RETRY | Step-level `@Retryable` with backoff, DB transaction as the retry unit, idempotency | calling DB / HTTP / Kafka / cache |
| [operation-events.md](operation-events.md) | EVT | `@PublishOutcome` + `@EventKey` success/failure/attempt events, listeners | announcing outcomes, audit, notifications |
| [operation-events-infra.md](operation-events-infra.md) | EVTI | One-time machinery: annotations, event records, interceptor, advisor, retry bridge | new service / changing the machinery |
| [concurrency.md](concurrency.md) | CONC | Virtual threads, structured concurrency, gatherers, locking | parallel / async work |
| [task-executor.md](task-executor.md) | EXEC | Interceptor-aware virtual-thread executors, `TaskInterceptor` chain | new service / any work on another thread |
| [request-context-headers.md](request-context-headers.md) | HDR | Standard headers: `X-Request-Id`, `X-Source-System`, `X-Tenant-Id`, `X-Requested-By`. Trust, formats, outbound rules | endpoints / outbound calls |
| [context-propagation.md](context-propagation.md) | CTX | `ScopedValue` request context, filter, outbound headers | new service / cross-thread context |
| [http-clients.md](http-clients.md) | HTTP | `@HttpExchange` interfaces, `@ImportHttpServices`, timeouts | calling other services |
| [persistence-jpa.md](persistence-jpa.md) | JPA | Entities, repositories, transactions, N+1 | database work |
| [../common/integration-testing.md](../common/integration-testing.md) | IT | Standalone `integration-tests/` project: Cucumber JVM + Gherkin, end to end against a running service | acceptance / end-to-end tests |
| [../common/local-development.md](../common/local-development.md) | LOCAL | Docker Compose infra, `.env` / `.env_secret`, app and infra start/stop/restart/status scripts | new service / new dependency / new env var |
| [../common/database-schema.md](../common/database-schema.md) | SQL | Liquibase SQL in `packaging/sql`: types, sequences, tables, indexes, FKs, roles and grants | any schema change |
| [observability.md](observability.md) | OBS | Standard log fields, constant messages, outcome logging, metrics, health probes | always for services |
| [testing.md](testing.md) | TEST | Unit, slice, integration tests, Testcontainers, coverage | writing tests |
| [authentication.md](authentication.md) | AUTH | JWT resource server, `Caller` principal, method security, security context on worker threads | new service / auth / permissions |
| [../common/helm-deployment.md](../common/helm-deployment.md) | HELM / ARGO | `packaging/deployment`: layered Helm values per cloud/env, Argo CD Applications, `validate.sh` | deployment / new env or cloud |
| [container-image.md](container-image.md) | IMG | Three-stage Dockerfile: Maven build → layer extract → distroless `java25-debian13:nonroot` | Dockerfile / image change |
| [security.md](security.md) | SEC | Secrets, input validation, tenant isolation, SSRF, safe logging | user input / secrets |

## Task → Docs

| Task | Load (in order) |
|---|---|
| Scaffold a new service | language-features, code-style, project-structure, maven-build, configuration, task-executor, authentication, request-context-headers, context-propagation, observability, operation-events-infra, container-image, ../common/helm-deployment, ../common/database-schema, ../common/local-development |
| Add a REST endpoint | language-features, code-style, rest-api, request-context-headers, authentication, error-handling, testing |
| Add or change permissions / roles | authentication, security |
| Call another service over HTTP | http-clients, error-handling, retry, request-context-headers |
| Add a retryable step (DB transaction, HTTP, Kafka, cache) | retry, error-handling, operation-events |
| Publish or react to an operation's outcome | operation-events, task-executor |
| Add an entity / query / migration | ../common/database-schema, persistence-jpa, code-style, retry, testing |
| Parallelise / fan-out work | concurrency, task-executor, error-handling |
| Add a cross-thread concern (MDC, security, metrics) | task-executor, context-propagation |
| Add or change config | configuration, security, ../common/local-development |
| Write end-to-end / acceptance (Cucumber) tests | ../common/integration-testing |
| Write or fix tests only | testing, code-style |
| Code review | code-style, then the docs matching the files changed |
| Dependency / build change | maven-build |
| Deploy, add an environment or cloud, change replicas/resources/env vars/secrets | ../common/helm-deployment, configuration |
| Create or change the Dockerfile / image | container-image, maven-build, security |
