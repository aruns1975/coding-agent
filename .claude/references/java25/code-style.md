---
id: java25/code-style
title: Code Style, Naming & Null Handling
code: STYLE
load_when: writing or reviewing any Java code
related: [java25/language-features, java25/maven-build]
---

# Code Style, Naming & Null Handling

Formatting is automated (Spotless, see `maven-build.md`). This doc covers what a formatter can't:
naming, immutability, nulls, dependency injection and Lombok.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-STYLE-01 | MUST | Classes `PascalCase`, methods/fields `camelCase`, constants `UPPER_SNAKE_CASE`, packages lowercase with no underscores. |
| J-STYLE-02 | MUST | Name by role: `*Controller`, `*Service`, `*Repository`, `*Client`, `*Properties`, `*Mapper`, `*Request`/`*Response` (DTOs), `*Event`. |
| J-STYLE-03 | MUST | Use constructor injection only, with `final` fields. No field or setter `@Autowired`. |
| J-STYLE-04 | MUST | Mark nullability with JSpecify: `@NullMarked` per package (`package-info.java`), `@Nullable` for the exceptions. |
| J-STYLE-05 | MUST | Return `Optional<T>` from lookups that may find nothing. Never return `null` collections — return empty ones. |
| J-STYLE-06 | MUST NOT | Use `Optional` for fields, method parameters or collections. |
| J-STYLE-07 | SHOULD | Prefer immutable collections (`List.of`, `stream().toList()`, `Map.copyOf`) and defensive copies in records. |
| J-STYLE-08 | SHOULD | Keep methods ≤ 30 lines and classes ≤ 300 lines; extract collaborators when exceeded. |
| J-STYLE-09 | SHOULD | Use Lombok only for `@Slf4j`, `@RequiredArgsConstructor`, `@Builder` (on records with > 3 components), and entity `@Getter`/`@Setter`. |
| J-STYLE-10 | MUST NOT | Use `@Data`, Lombok `@lombok.Value`, `@AllArgsConstructor` or `@EqualsAndHashCode` on JPA entities. |
| J-STYLE-11 | MUST NOT | Use wildcard imports or leave unused imports/commented-out code. |
| J-STYLE-12 | SHOULD | Comment the *why*, not the *what*. Public API types get a one-line Javadoc. |

## Examples

### J-STYLE-03 — Constructor injection

```java
// ❌
@Service
public class ShipmentService {
    @Autowired private ShipmentRepository repository;
}
```

```java
// ✅
@Service
@RequiredArgsConstructor
public class ShipmentService {
    private final ShipmentRepository repository;
    private final Clock clock;
}
```

### J-STYLE-04 — JSpecify null-marking

```java
// src/main/java/com/acme/shipment/package-info.java
@NullMarked
package com.acme.shipment;

import org.jspecify.annotations.NullMarked;
```

```java
public @Nullable String carrierNote() { return note; }   // only nullable things are annotated
```

### J-STYLE-05/06 — Optional

```java
// ❌
public Shipment find(String id) { return repo.findById(id).orElse(null); }
public void update(Optional<String> note) { … }
```

```java
// ✅
public Optional<Shipment> find(String id) { return repo.findById(id); }

public Shipment get(String id) {
    return repo.findById(id).orElseThrow(() -> ApplicationException.notFound("shipment", id));
}
```

### J-STYLE-07 — Defensive copy in a record

```java
public record Route(String id, List<Stop> stops) {
    public Route { stops = List.copyOf(stops); }
}
```

## Template — service class skeleton

```java
package {{base.package}}.{{feature}};

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** {{One-line purpose of the service.}} */
@Slf4j
@Service
@RequiredArgsConstructor
public class {{Feature}}Service {

    private final {{Feature}}Repository repository;

    @Transactional(readOnly = true)
    public {{Feature}}Response get(String id) {
        return repository.findById(id)
                .map({{Feature}}Mapper::toResponse)
                .orElseThrow(() -> ApplicationException.notFound("{{feature}}", id));
    }
}
```

## Review checklist

- [ ] J-STYLE-03 No `@Autowired` on fields/setters.
- [ ] J-STYLE-04 New packages have `package-info.java` with `@NullMarked`.
- [ ] J-STYLE-05 No method returns `null` for "not found" or empty collections.
- [ ] J-STYLE-08 No method > 30 lines / class > 300 lines without justification.
- [ ] J-STYLE-10 No `@Data` on entities.
