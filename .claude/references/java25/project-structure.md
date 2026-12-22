---
id: java25/project-structure
title: Project Structure & Layering
code: PKG
load_when: scaffolding a service, adding a feature, or moving classes between packages
related: [java25/maven-build, java25/code-style]
---

# Project Structure & Layering

Package **by feature**, then by layer inside the feature. A feature can be read, tested and
deleted as a unit. Cross-cutting infrastructure lives in a small number of shared packages.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-PKG-01 | MUST | Use the standard Maven layout (`src/main/java`, `src/main/resources`, `src/test/java`, `src/test/resources`). |
| J-PKG-02 | MUST | Top-level packages under the base package are **features** (`shipment`, `carrier`) plus `config`, `common`, `context`. |
| J-PKG-03 | MUST | Dependencies flow one way: `api` → `service` → `domain` ← `persistence`/`client`. `domain` imports nothing from Spring Web or JPA-specific infra other than entity annotations. |
| J-PKG-04 | MUST | Controllers contain no business logic: they validate, delegate to one service call, and map the result. |
| J-PKG-05 | MUST NOT | Return JPA entities from controllers or put them on message topics — map to DTO records. |
| J-PKG-06 | SHOULD | Keep classes package-private unless used outside the feature. |
| J-PKG-07 | MUST NOT | Create cyclic dependencies between features. Shared types move to `common`. |
| J-PKG-08 | SHOULD | Exactly one `@SpringBootApplication` class, in the base package. |

## Layout

```
{{service-name}}/
├── pom.xml
├── .env / .env_secret.example   ← local variables; .env_secret is git-ignored (common/local-development.md)
├── local/                       ← docker-compose.yml for local infra
├── scripts/                     ← app/ and infra/ start, stop, restart, status
├── packaging/
│   ├── docker/                  ← Dockerfile, Dockerfile.dockerignore, build-image.sh (container-image.md)
│   ├── deployment/              ← Helm values per cloud/env + Argo CD applications (common/helm-deployment.md)
│   └── sql/                     ← Liquibase SQL: admin/ (roles, schema) and owner/ (types … FKs) (common/database-schema.md)
├── src/main/java/{{base/package/path}}/
│   ├── {{App}}Application.java
│   ├── config/                    ← @Configuration, @ConfigurationProperties records
│   ├── context/                   ← RequestContext, filter, propagator (see context-propagation.md)
│   ├── common/
│   │   ├── error/                 ← exception types, GlobalExceptionHandler
│   │   └── …                      ← shared value objects only
│   └── shipment/                  ← one folder per feature
│       ├── api/                   ← ShipmentController, ShipmentRequest/Response records
│       ├── service/               ← ShipmentService (transaction boundary)
│       ├── domain/                ← Shipment entity, ShipmentStatus, domain rules
│       ├── persistence/           ← ShipmentRepository
│       └── client/                ← outbound @HttpExchange interfaces used only by this feature
├── src/main/resources/
│   └── application.yaml
└── src/test/java/…                ← mirrors main; *Test (unit) and *IT (integration)
```

## Examples

### J-PKG-04/05 — Thin controller, DTO out

```java
// ❌ Business logic and entity leakage in the controller
@GetMapping("/{id}")
Shipment get(@PathVariable String id) {
    var s = repository.findById(id).orElseThrow();
    if (s.getStatus() == CANCELLED) s.setVisible(false);
    return s;
}
```

```java
// ✅
@GetMapping("/{id}")
ShipmentResponse get(@PathVariable String id) {
    return shipmentService.get(id);
}
```

## Template — new feature skeleton

```
{{feature}}/
├── api/{{Feature}}Controller.java
├── api/{{Feature}}Request.java          (record + jakarta.validation annotations)
├── api/{{Feature}}Response.java         (record)
├── service/{{Feature}}Service.java
├── service/{{Feature}}Mapper.java       (static methods entity ↔ DTO)
├── domain/{{Feature}}.java              (entity)
├── persistence/{{Feature}}Repository.java
└── package-info.java                    (@NullMarked)
```

## Review checklist

- [ ] J-PKG-02 New code sits under a feature package, not a global `controllers/` or `services/`.
- [ ] J-PKG-03 No `api` → `persistence` imports; no `domain` → `api` imports.
- [ ] J-PKG-05 Controllers and messages expose records, never entities.
- [ ] J-PKG-07 No cycles between feature packages.
