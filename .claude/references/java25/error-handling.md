---
id: java25/error-handling
title: Error Handling & Retryability
code: ERR
load_when: throwing/catching/translating exceptions, mapping errors to HTTP, deciding whether a failure is retryable
related: [java25/retry, java25/rest-api, java25/http-clients, java25/observability]
---

# Error Handling & Retryability

One application exception type carries a typed `ErrorType`. The `ErrorType` owns the HTTP status, a
stable code, and whether the failure is **retryable**: whether the same call can succeed later with
no change to the request. A single `@RestControllerAdvice` turns errors into RFC 9457 `ProblemDetail`.
This doc only decides *whether* a failure is retryable. *How* to retry is in `retry.md`.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-ERR-01 | MUST | Throw `ApplicationException.of(ErrorType.X, "safe message")` for expected failures. Do not create a new exception class per case. |
| J-ERR-02 | MUST | `ErrorType` owns the HTTP status, a stable machine-readable `code` and the `retryable` flag. Add an enum constant, not a new mapping elsewhere. |
| J-ERR-03 | MUST | One `GlobalExceptionHandler` (`@RestControllerAdvice`) returns `ProblemDetail` for every error, with `code`, `retryable` and `requestId` properties. |
| J-ERR-04 | MUST | Log unexpected exceptions **once**, at the handler, with the stack trace. Return a generic 500 message. |
| J-ERR-05 | MUST NOT | Swallow exceptions (`catch (Exception _) {}`) or log-and-rethrow at every layer. |
| J-ERR-06 | MUST NOT | Put internal details (SQL, hostnames, class names, causes) in the client-facing `detail`. |
| J-ERR-07 | MUST | Catch the narrowest exception type. Catching `Exception`/`Throwable` is only allowed at boundaries (handler, listener, scheduler). |
| J-ERR-08 | MUST | Classify retryability with the table below. Client errors (4xx) are not retryable: resending the same request gets the same answer. The exceptions are 404, 408 and 429 from a **downstream**. A 401 from an expired token is fixed by the auth interceptor refreshing it, not by retrying. |
| J-ERR-09 | MUST | Decide retryability only through `Failures.isRetryable(throwable)`. Never inspect status codes or exception types in retry code. |
| J-ERR-10 | SHOULD | Restore the interrupt flag when catching `InterruptedException`. |
| J-ERR-11 | MUST | Translate other dependency failures (Kafka, Redis, S3, queues) to `ApplicationException` **inside the step that calls them**, with the matching `ErrorType` and the original `cause`. |
| J-ERR-12 | MUST | Override the type's default only with `.withRetryable(boolean)` and a comment that says why. |
| J-ERR-13 | MUST | A downstream 404 that means "absent" is not an error. Return `Optional.empty()` before it becomes an exception (J-HTTP-06). Only a 404 for something that must exist becomes `DOWNSTREAM_NOT_FOUND`. |

### Retryability classification (J-ERR-08)

| Failure | `ErrorType` | Retryable |
|---|---|---|
| Our validation, auth, not found, conflict, business rule (400/401/403/404/409/422) | `VALIDATION_FAILED` … `BUSINESS_RULE_VIOLATED` | no |
| Downstream 400, 401, 403, 405, 409, 410, 413, 415, 422 | `DOWNSTREAM_REJECTED` | no |
| Downstream 404 for a resource that must exist (routing, deploy, replication lag) | `DOWNSTREAM_NOT_FOUND` | yes |
| Downstream 429 | `DOWNSTREAM_THROTTLED` | yes |
| Downstream 408, 504, read timeout | `DOWNSTREAM_TIMEOUT` | yes |
| Downstream 500, 502, 503, connection refused/reset, broker or cache down | `DOWNSTREAM_UNAVAILABLE` | yes |
| Downstream 501, 505 and other 5xx | `DOWNSTREAM_REJECTED` | no |
| DB: cannot get a connection, deadlock, lock/query timeout, optimistic lock | *(Spring `DataAccessException`)* | yes |
| DB: constraint violation, bad SQL, data too long | *(Spring `DataAccessException`)* | no |
| Anything unknown | `INTERNAL` | no |

## Template — `common/error/ErrorType.java`

```java
public enum ErrorType {
    VALIDATION_FAILED     (HttpStatus.BAD_REQUEST,           "VALIDATION_FAILED",       false),
    UNAUTHORIZED          (HttpStatus.UNAUTHORIZED,          "UNAUTHORIZED",            false),
    FORBIDDEN             (HttpStatus.FORBIDDEN,             "FORBIDDEN",               false),
    NOT_FOUND             (HttpStatus.NOT_FOUND,             "NOT_FOUND",               false),
    CONFLICT              (HttpStatus.CONFLICT,              "CONFLICT",                false),
    BUSINESS_RULE_VIOLATED(HttpStatus.UNPROCESSABLE_CONTENT, "BUSINESS_RULE_VIOLATED",  false),
    DOWNSTREAM_REJECTED   (HttpStatus.BAD_GATEWAY,           "DOWNSTREAM_REJECTED",     false),
    DOWNSTREAM_NOT_FOUND  (HttpStatus.BAD_GATEWAY,           "DOWNSTREAM_NOT_FOUND",    true),
    DOWNSTREAM_THROTTLED  (HttpStatus.SERVICE_UNAVAILABLE,   "DOWNSTREAM_THROTTLED",    true),
    DOWNSTREAM_TIMEOUT    (HttpStatus.GATEWAY_TIMEOUT,       "DOWNSTREAM_TIMEOUT",      true),
    DOWNSTREAM_UNAVAILABLE(HttpStatus.SERVICE_UNAVAILABLE,   "DOWNSTREAM_UNAVAILABLE",  true),
    INTERNAL              (HttpStatus.INTERNAL_SERVER_ERROR, "INTERNAL",                false);

    private final HttpStatus status; private final String code; private final boolean retryable;
    ErrorType(HttpStatus status, String code, boolean retryable) { this.status = status; this.code = code; this.retryable = retryable; }
    public HttpStatus status() { return status; }
    public String code() { return code; }
    public boolean retryable() { return retryable; }
    /** J-ERR-08: classifies an HTTP status returned by a downstream service. */
    public static ErrorType forDownstreamStatus(int status) {
        return switch (status) {
            case 404 -> DOWNSTREAM_NOT_FOUND;
            case 429 -> DOWNSTREAM_THROTTLED;
            case 408, 504 -> DOWNSTREAM_TIMEOUT;
            case 500, 502, 503 -> DOWNSTREAM_UNAVAILABLE;
            default -> DOWNSTREAM_REJECTED;          // other 4xx, 501, 505, …
        };
    }
}
```

## Template — `common/error/ApplicationException.java`

```java
public final class ApplicationException extends RuntimeException {
    private final ErrorType type;
    private final boolean retryable;
    private ApplicationException(ErrorType type, String message, @Nullable Throwable cause, boolean retryable) {
        super(message, cause); this.type = type; this.retryable = retryable;
    }

    public static ApplicationException of(ErrorType type, String message) {
        return new ApplicationException(type, message, null, type.retryable());
    }
    public static ApplicationException of(ErrorType type, String message, Throwable cause) {
        return new ApplicationException(type, message, cause, type.retryable());
    }
    public static ApplicationException notFound(String resource, Object id) {
        return of(ErrorType.NOT_FOUND, resource + " " + id + " not found");
    }
    /** J-ERR-12: overrides the type's default. Always comment why. */
    public ApplicationException withRetryable(boolean value) {
        return new ApplicationException(type, getMessage(), getCause(), value);
    }
    public ErrorType type() { return type; }
    public boolean retryable() { return retryable; }
}
```

## Template — `common/error/Failures.java` (the only retryability decision, J-ERR-09)

```java
public final class Failures {
    private Failures() {}
    public static boolean isRetryable(Throwable failure) {
        return switch (failure) {
            case ApplicationException e -> e.retryable();
            case RestClientResponseException e -> ErrorType.forDownstreamStatus(e.getStatusCode().value()).retryable();
            case ResourceAccessException _ -> true;              // connect refused/reset, read timeout
            case TransientDataAccessException _ -> true;         // deadlock, lock/query timeout, optimistic lock
            case RecoverableDataAccessException _ -> true;
            case DataAccessResourceFailureException _ -> true;   // includes CannotGetJdbcConnectionException
            default -> false;                                    // constraint violations, bugs, unknown
        };
    }
}
```

## Template — `common/error/GlobalExceptionHandler.java`

```java
@Slf4j
@RestControllerAdvice
class GlobalExceptionHandler {
    @ExceptionHandler(ApplicationException.class)
    ProblemDetail handleApplication(ApplicationException ex) {
        log.warn("Request failed: type={} retryable={} message={}", ex.type(), ex.retryable(), ex.getMessage(), ex.getCause());
        return problem(ex.type(), ex.getMessage(), ex.retryable());
    }
    @ExceptionHandler(MethodArgumentNotValidException.class)
    ProblemDetail handleValidation(MethodArgumentNotValidException ex) {
        var pd = problem(ErrorType.VALIDATION_FAILED, "Request validation failed", false);
        pd.setProperty("errors", ex.getBindingResult().getFieldErrors().stream()
                .map(fe -> Map.of("field", fe.getField(), "message", String.valueOf(fe.getDefaultMessage()))).toList());
        return pd;
    }
    @ExceptionHandler(AccessDeniedException.class)          // @PreAuthorize failures (J-AUTH-07)
    ProblemDetail handleAccessDenied(AccessDeniedException ex) { return problem(ErrorType.FORBIDDEN, "Access denied", false); }
    @ExceptionHandler(Exception.class)                       // J-ERR-07: boundary catch-all
    ProblemDetail handleUnexpected(Exception ex) {
        log.error("Unhandled exception", ex);                   // J-ERR-04: log once, with stack
        return problem(ErrorType.INTERNAL, "An unexpected error occurred", false);
    }
    private static ProblemDetail problem(ErrorType type, String detail, boolean retryable) {
        var pd = ProblemDetail.forStatusAndDetail(type.status(), detail);
        pd.setTitle(type.status().getReasonPhrase());
        pd.setProperty("code", type.code());
        pd.setProperty("retryable", retryable);                 // tells our callers whether to retry
        pd.setProperty("requestId", RequestContextHolder.current().map(RequestContext::requestId)
                .orElse(MDC.get("requestId")));                 // MDC: 401/403 happen before the context is bound
        return pd;
    }
}
```

## Examples — J-ERR-05/06 (don't swallow, don't leak) and J-ERR-11 (translate at the step)

```java
// ❌
catch (Exception e) { throw new RuntimeException("DB error: " + e.getMessage()); }
// ✅ translate the expected one (not retryable), let the rest reach the handler
catch (DataIntegrityViolationException e) { throw ApplicationException.of(ErrorType.CONFLICT, "Reference already exists", e); }

// ✅ J-ERR-11: a non-HTTP dependency (Kafka)
try {
    kafka.send(topic, key, payload).get(5, TimeUnit.SECONDS);
} catch (ExecutionException e) {
    var type = e.getCause() instanceof org.apache.kafka.common.errors.RetriableException
            ? ErrorType.DOWNSTREAM_UNAVAILABLE : ErrorType.DOWNSTREAM_REJECTED;
    throw ApplicationException.of(type, "Could not publish transfer event", e.getCause());
} catch (TimeoutException e) {
    throw ApplicationException.of(ErrorType.DOWNSTREAM_TIMEOUT, "Kafka send timed out", e);
} catch (InterruptedException e) {
    Thread.currentThread().interrupt();                                  // J-ERR-10
    throw ApplicationException.of(ErrorType.INTERNAL, "Interrupted while publishing", e);
}
```

## Review checklist

- [ ] J-ERR-01 No new `*Exception` classes for business cases.
- [ ] J-ERR-02 New `ErrorType` constants declare `retryable` and match the J-ERR-08 table.
- [ ] J-ERR-03 All error responses are `ProblemDetail` with `code` and `retryable`.
- [ ] J-ERR-04/05 No duplicate logging and no empty catches.
- [ ] J-ERR-06 `detail` strings contain no internals.
- [ ] J-ERR-09 No status-code or exception-type checks in retry code. `Failures.isRetryable` is the only one.
- [ ] J-ERR-11 Translated exceptions keep their `cause`.
- [ ] J-ERR-12 Every `withRetryable(...)` has a comment.
