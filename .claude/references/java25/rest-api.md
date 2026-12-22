---
id: java25/rest-api
title: REST API Design
code: API
load_when: adding or changing HTTP endpoints, request/response DTOs, or validation
related: [java25/request-context-headers, java25/error-handling, java25/project-structure, java25/testing]
---

# REST API Design

Resource-oriented JSON over HTTP. Contracts are records, validated at the edge, and versioned in
the path. Errors use RFC 9457 `application/problem+json` (see `error-handling.md`).

## Rules

| ID | Level | Rule |
|---|---|---|
| J-API-01 | MUST | Base path `/api/v{n}/{resource}`; resources are plural kebab-case nouns (`/api/v1/shipments`). |
| J-API-02 | MUST NOT | Use trailing slashes or verbs in paths. Use `POST /shipments/{id}/cancellation`, not `/cancelShipment`. |
| J-API-03 | MUST | Request and response bodies are records named `{Action}{Resource}Request` / `{Resource}Response`. |
| J-API-04 | MUST | Validate input with Jakarta Validation on the record and `@Valid` on the parameter. Constrain path/query params too (`@Positive`, `@Size`). |
| J-API-05 | MUST | Status codes: `200` read/update, `201` + `Location` create, `202` async accepted, `204` delete, `4xx`/`5xx` via problem details. |
| J-API-06 | MUST | Paginate collection endpoints (`page`, `size`, max size 100) and return a `PageResponse<T>` record, not Spring's `Page`. |
| J-API-07 | MUST | JSON fields are `camelCase`; timestamps are ISO-8601 UTC `Instant`; money is a string decimal + currency. |
| J-API-08 | SHOULD | Make `PUT`/`DELETE` idempotent. Accept an `Idempotency-Key` header on non-idempotent `POST`s that create money/state. |
| J-API-09 | MUST | Document every endpoint with springdoc annotations (`@Operation`, `@ApiResponse`) on the controller. |
| J-API-10 | SHOULD | Jackson 3 is used (`tools.jackson.*` for databind). Annotations remain `com.fasterxml.jackson.annotation.*`. |
| J-API-11 | MUST NOT | Expose internal IDs, stack traces, or entity graphs in responses. |
| J-API-12 | MUST | Every `/api/**` endpoint accepts the standard context headers (`X-Request-Id`, `X-Source-System`, `X-Tenant-Id`, `X-Requested-By`), which filters handle. Controllers never declare `@RequestHeader` for them. See `request-context-headers.md`. |

## Examples

### J-API-04 — Validated request record

```java
public record CreateShipmentRequest(
        @NotBlank @Size(max = 64) String reference,
        @NotNull @Valid AddressDto origin,
        @NotNull @Valid AddressDto destination,
        @NotNull @Future Instant pickupAt) {}
```

### J-API-05 — Create returns 201 + Location

```java
// ❌ 200 with body only
@PostMapping
ShipmentResponse create(@RequestBody CreateShipmentRequest req) { return service.create(req); }
```

```java
// ✅
@PostMapping
ResponseEntity<ShipmentResponse> create(@Valid @RequestBody CreateShipmentRequest request) {
    var created = service.create(request);
    var location = URI.create("/api/v1/shipments/" + created.id());
    return ResponseEntity.created(location).body(created);
}
```

### J-API-06 — Page response

```java
public record PageResponse<T>(List<T> items, int page, int size, long totalItems) {
    public static <E, T> PageResponse<T> from(Page<E> page, Function<E, T> mapper) {
        return new PageResponse<>(page.map(mapper).getContent(), page.getNumber(), page.getSize(), page.getTotalElements());
    }
}
```

## Template — controller

```java
package {{base.package}}.{{feature}}.api;

@Validated
@RestController
@RequestMapping("/api/v1/{{resources}}")
@RequiredArgsConstructor
@Tag(name = "{{Resources}}")
class {{Feature}}Controller {

    private final {{Feature}}Service service;

    @Operation(summary = "Get a {{resource}} by id")
    @GetMapping("/{id}")
    {{Feature}}Response get(@PathVariable @NotBlank String id) {
        return service.get(id);
    }

    @Operation(summary = "List {{resources}}")
    @GetMapping
    PageResponse<{{Feature}}Response> list(
            @RequestParam(defaultValue = "0") @PositiveOrZero int page,
            @RequestParam(defaultValue = "20") @Min(1) @Max(100) int size) {
        return service.list(PageRequest.of(page, size));
    }

    @Operation(summary = "Create a {{resource}}")
    @PostMapping
    ResponseEntity<{{Feature}}Response> create(@Valid @RequestBody Create{{Feature}}Request request) {
        var created = service.create(request);
        return ResponseEntity.created(URI.create("/api/v1/{{resources}}/" + created.id())).body(created);
    }

    @Operation(summary = "Delete a {{resource}}")
    @DeleteMapping("/{id}")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    void delete(@PathVariable @NotBlank String id) {
        service.delete(id);
    }
}
```

## Review checklist

- [ ] J-API-01/02 Paths are versioned, plural, kebab-case, with no trailing slash or verbs.
- [ ] J-API-04 Every `@RequestBody` has `@Valid` and the record has constraints.
- [ ] J-API-05 POST-create returns 201 + `Location`.
- [ ] J-API-06 List endpoints are paginated with a max size.
- [ ] J-API-11 No entity or internal field leaks.
- [ ] J-API-12 No `@RequestHeader` for context headers. Tenant/user are never taken from the body or path.
