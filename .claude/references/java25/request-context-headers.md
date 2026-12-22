---
id: java25/request-context-headers
title: Request Context Headers — the HTTP contract
code: HDR
load_when: adding/changing endpoints or controllers, calling other services, reading tenant/user/request ID/source system
related: [java25/context-propagation, java25/authentication, java25/rest-api, java25/observability]
---

# Request Context Headers — the HTTP contract

Every `/api/**` call carries four context headers. Filters read them, check them against the
verified token, and bind them as `RequestContext` (`context-propagation.md`). **Controllers never
read them.** Services read the values through `RequestContextHolder`.

| Header | `RequestContext` field | Meaning | Required | Trusted source | On outbound calls |
|---|---|---|---|---|---|
| `X-Request-Id` | `requestId` | One ID for the whole end-to-end request, the same on every service hop | No. Generated (UUID) if missing or malformed | header | forwarded unchanged; echoed on the response |
| `X-Source-System` | `sourceSystem` | The system that made **this** call (`order-service`, `web-portal`) | **Yes**. The API gateway sets it for external traffic | header | replaced with **our** service name |
| `X-Tenant-Id` | `tenantId` | The tenant the call acts for | When the operation is tenant-scoped | token claim `tenant_id`; header only from service callers | forwarded |
| `X-Requested-By` | `requestedBy` | Opaque ID of the user/principal the call is made for | Always resolved | user token `sub`; service callers: header, else their client ID | forwarded |

## Rules

| ID | Level | Rule |
|---|---|---|
| J-HDR-01 | MUST | Use exactly these header names and field names. Don't invent aliases (`X-Correlation-Id`, `X-User-Id`, `X-Tenant`, `tenant` query param). |
| J-HDR-02 | MUST NOT | Declare `@RequestHeader` for context headers in controllers, or accept tenant/user in a body, path or query param for authorization. Read `RequestContextHolder` in the service. |
| J-HDR-03 | MUST | `X-Request-Id`: accept it if it matches `[A-Za-z0-9._:-]{1,64}`, otherwise generate a UUID. Never reject a request because of it. Echo it on every response, including errors. |
| J-HDR-04 | MUST | `X-Source-System` is required on `/api/**` and must match `[a-z][a-z0-9-]{1,63}`. Missing or malformed → `400 VALIDATION_FAILED`. |
| J-HDR-05 | MUST | Take the tenant from the verified token (`Caller.tenantId()`). Only service callers (`Caller.isService()`, J-AUTH-04) may supply `X-Tenant-Id` without one. If header and claim disagree → `403 FORBIDDEN`. |
| J-HDR-06 | MUST | `X-Requested-By` from a user token must equal `sub` (otherwise `403`). From a service caller it names the end user. If absent, use the service's own client ID. |
| J-HDR-07 | MUST | `tenantId` must match `[A-Za-z0-9_-]{1,64}`, and `requestedBy` must match `[A-Za-z0-9._:-]{1,128}`. Both are opaque IDs, never emails or names (J-OBS-05). |
| J-HDR-08 | MUST | Tenant-scoped services call `RequestContextHolder.requireTenantId()`. It throws `400 VALIDATION_FAILED` when there is no tenant. |
| J-HDR-09 | MUST | Outbound calls forward `X-Request-Id`, `X-Tenant-Id` and `X-Requested-By`, and set `X-Source-System` to our own `app.service.name` (`RequestContextPropagator`). |
| J-HDR-10 | MUST | Messages (Kafka, queues) carry the same four headers, and consumers bind them as `RequestContext` before processing. |
| J-HDR-11 | MUST | Document the headers on every operation with the `ContextHeadersOperationCustomizer`, not per controller. |
| J-HDR-12 | MUST | Test the four cases: header generated, header echoed, missing `X-Source-System` → 400, tenant mismatch → 403. |

## Template — `context/ContextHeaders.java`

```java
public final class ContextHeaders {
    public static final String REQUEST_ID = "X-Request-Id";
    public static final String SOURCE_SYSTEM = "X-Source-System";
    public static final String TENANT_ID = "X-Tenant-Id";
    public static final String REQUESTED_BY = "X-Requested-By";
    private ContextHeaders() {}
}
```

## Template — `context/RequestContextResolver.java` (J-HDR-04…07)

```java
@Component
class RequestContextResolver {
    private static final Pattern SYSTEM = Pattern.compile("[a-z][a-z0-9-]{1,63}");
    private static final Pattern TENANT = Pattern.compile("[A-Za-z0-9_-]{1,64}");
    private static final Pattern PRINCIPAL = Pattern.compile("[A-Za-z0-9._:-]{1,128}");

    RequestContext resolve(HttpServletRequest request, String requestId, @Nullable Authentication auth) {
        String sourceSystem = header(request, SOURCE_SYSTEM, SYSTEM);
        if (sourceSystem == null) throw invalid(SOURCE_SYSTEM + " header is required");

        @Nullable Caller caller = auth != null && auth.getPrincipal() instanceof Caller c ? c : null;   // authentication.md
        boolean service = caller != null && caller.isService();

        String claimTenant = caller == null ? null : caller.tenantId();
        String headerTenant = header(request, TENANT_ID, TENANT);
        if (headerTenant != null && claimTenant != null && !headerTenant.equals(claimTenant)) throw forbidden(TENANT_ID);
        if (headerTenant != null && claimTenant == null && !service) throw forbidden(TENANT_ID);
        String tenantId = claimTenant != null ? claimTenant : headerTenant;

        String subject = caller == null ? null : caller.isService() ? caller.clientId() : caller.subject();
        String headerUser = header(request, REQUESTED_BY, PRINCIPAL);
        if (headerUser != null && !service && !headerUser.equals(subject)) throw forbidden(REQUESTED_BY);
        String requestedBy = headerUser != null ? headerUser : subject;

        return new RequestContext(requestId, sourceSystem, tenantId, requestedBy);
    }

    private static @Nullable String header(HttpServletRequest request, String name, Pattern format) {
        String value = request.getHeader(name);
        if (value == null || value.isBlank()) return null;
        if (!format.matcher(value).matches()) throw invalid(name + " header is malformed");
        return value;
    }

    private static ApplicationException invalid(String detail) { return ApplicationException.of(ErrorType.VALIDATION_FAILED, detail); }
    private static ApplicationException forbidden(String header) {
        return ApplicationException.of(ErrorType.FORBIDDEN, header + " does not match the authenticated caller");
    }
}
```

## Template — `config/ContextHeadersOperationCustomizer.java` (J-HDR-11)

```java
@Component
class ContextHeadersOperationCustomizer implements GlobalOperationCustomizer {
    @Override
    public Operation customize(Operation operation, HandlerMethod handlerMethod) {
        return operation
                .addParametersItem(header(REQUEST_ID, false, "End-to-end request ID. Generated if absent; echoed on the response."))
                .addParametersItem(header(SOURCE_SYSTEM, true, "Calling system, e.g. order-service."))
                .addParametersItem(header(TENANT_ID, false, "Tenant. Only service callers may send it without a token claim."))
                .addParametersItem(header(REQUESTED_BY, false, "User a service is calling for. Must equal the token subject for user tokens."));
    }

    private static Parameter header(String name, boolean required, String description) {
        return new HeaderParameter().name(name).required(required).description(description).schema(new StringSchema());
    }
}
```

## Examples

```java
// ❌ controller reads context headers and trusts them
@GetMapping("/{id}")
ShipmentResponse get(@PathVariable UUID id, @RequestHeader("X-Tenant-Id") String tenant) {
    return service.get(tenant, id);
}

// ✅ controller passes only resource input; the service reads the verified context
@GetMapping("/{id}")
ShipmentResponse get(@PathVariable UUID id) { return service.get(id); }

// in ShipmentService
var tenantId = RequestContextHolder.requireTenantId();
return repo.findByIdAndTenantId(id, tenantId).map(mapper::toResponse)
        .orElseThrow(() -> ApplicationException.notFound("Shipment", id));
```

## Review checklist

- [ ] J-HDR-01 Only the four standard header names are used.
- [ ] J-HDR-02 No `@RequestHeader` for context headers in controllers. No tenant/user taken from the body or path.
- [ ] J-HDR-05/06 Tenant and user come from the token, or from a service caller's headers. Mismatches → 403.
- [ ] J-HDR-08 Tenant-scoped services call `requireTenantId()`.
- [ ] J-HDR-09 Outbound calls set our own `X-Source-System`.
- [ ] J-HDR-12 The four header tests exist.
