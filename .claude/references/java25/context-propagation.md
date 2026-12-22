---
id: java25/context-propagation
title: Request Context Propagation (ScopedValue)
code: CTX
load_when: scaffolding a service, reading request ID/tenant/user/source system, passing context to threads or downstream calls
related: [java25/request-context-headers, java25/task-executor, java25/http-clients, java25/observability]
---

# Request Context Propagation (ScopedValue)

Request-scoped data is an immutable `RequestContext` record (`requestId`, `sourceSystem`, `tenantId`,
`requestedBy`) bound to a `ScopedValue` for the duration of the request. `ScopedValue` is final in
Java 25. It is immutable, bounded to a call scope, and doesn't leak across pooled threads the way
`ThreadLocal` does. The header contract (names, formats, trust) is in `request-context-headers.md`.

Context travels four ways, and none of them is the developer's job:

| Boundary | Mechanism |
|---|---|
| Inbound HTTP, before security | `RequestIdFilter`: resolves `X-Request-Id`, puts it in the MDC, echoes it on the response |
| Inbound HTTP, after security | `RequestContextFilter`: resolves the full context against the verified token and binds the `ScopedValue` |
| Request thread → worker thread | `RequestContextInterceptor` (a `TaskInterceptor`, see `task-executor.md`) rebinds it |
| Service → downstream HTTP | `RequestContextPropagator` sets the four headers |

## Rules

| ID | Level | Rule |
|---|---|---|
| J-CTX-01 | MUST | Represent context as an immutable `RequestContext` record. |
| J-CTX-02 | MUST | Bind it once per request in `RequestContextFilter`, ordered **after** Spring Security, with `ScopedValue.where(KEY, ctx).call(...)`. |
| J-CTX-03 | MUST | Read context only via `RequestContextHolder` (`current()`, `require()`, `requireTenantId()`). Only the `context` package touches the `ScopedValue` key. |
| J-CTX-04 | MUST | Resolve `X-Request-Id` in `RequestIdFilter` at highest precedence, so security failures are also logged with a request ID. |
| J-CTX-05 | MUST | Rely on `RequestContextInterceptor` to carry context to other threads. Scoped values are **not** inherited by executor threads. Never re-bind at call sites. |
| J-CTX-06 | MUST | Forward context headers on every outbound HTTP call via `RequestContextPropagator` (J-HDR-09). |
| J-CTX-07 | MUST | Mirror the context into the MDC (`requestId`, `sourceSystem`, `tenantId`, `requestedBy`) in try/finally. `MdcInterceptor` carries it to workers. |
| J-CTX-08 | MUST NOT | Use `ThreadLocal`/`InheritableThreadLocal` for request context. |
| J-CTX-09 | MUST | Turn context resolution failures into `ProblemDetail` through the `handlerExceptionResolver`. Filters run outside `@RestControllerAdvice`. |
| J-CTX-10 | MUST | Consumers and scheduled jobs bind a `RequestContext` themselves, with `sourceSystem` = our `app.service.name`. |

## Template — files (package `{{base.package}}.context`)

```java
public record RequestContext(String requestId, String sourceSystem,
                             @Nullable String tenantId, @Nullable String requestedBy) {
    public RequestContext { Objects.requireNonNull(requestId, "requestId"); Objects.requireNonNull(sourceSystem, "sourceSystem"); }
}
```

```java
public final class RequestContextHolder {
    static final ScopedValue<RequestContext> CONTEXT = ScopedValue.newInstance();   // package-private
    private RequestContextHolder() {}

    public static Optional<RequestContext> current() {
        return CONTEXT.isBound() ? Optional.of(CONTEXT.get()) : Optional.empty();
    }
    public static RequestContext require() {
        return current().orElseThrow(() -> new IllegalStateException("No RequestContext bound"));
    }
    /** J-HDR-08 */
    public static String requireTenantId() {
        return current().map(RequestContext::tenantId).orElseThrow(() ->
                ApplicationException.of(ErrorType.VALIDATION_FAILED, "Tenant is required (token claim or X-Tenant-Id)"));
    }
}
```

```java
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
class RequestIdFilter extends OncePerRequestFilter {
    static final String ATTRIBUTE = RequestIdFilter.class.getName();
    private static final Pattern VALID = Pattern.compile("[A-Za-z0-9._:-]{1,64}");

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String header = req.getHeader(ContextHeaders.REQUEST_ID);
        String requestId = header != null && VALID.matcher(header).matches() ? header : UUID.randomUUID().toString();
        req.setAttribute(ATTRIBUTE, requestId);
        res.setHeader(ContextHeaders.REQUEST_ID, requestId);                 // J-HDR-03: echoed, errors included
        MDC.put("requestId", requestId);
        try { chain.doFilter(req, res); } finally { MDC.remove("requestId"); }
    }
}
```

```java
@Component
@Order(SecurityProperties.DEFAULT_FILTER_ORDER + 1)                     // after Spring Security: token verified
class RequestContextFilter extends OncePerRequestFilter {
    private static final List<String> MDC_KEYS = List.of("sourceSystem", "tenantId", "requestedBy");
    private final RequestContextResolver resolver;
    private final HandlerExceptionResolver errors;

    RequestContextFilter(RequestContextResolver resolver, @Qualifier("handlerExceptionResolver") HandlerExceptionResolver errors) {
        this.resolver = resolver; this.errors = errors;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest req) { return !req.getServletPath().startsWith("/api/"); }

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        RequestContext ctx;
        try {
            ctx = resolver.resolve(req, (String) req.getAttribute(RequestIdFilter.ATTRIBUTE),
                    SecurityContextHolder.getContext().getAuthentication());
        } catch (ApplicationException e) {
            errors.resolveException(req, res, null, e);                     // J-CTX-09: → GlobalExceptionHandler
            return;
        }
        MDC.put("sourceSystem", ctx.sourceSystem());
        if (ctx.tenantId() != null) MDC.put("tenantId", ctx.tenantId());
        if (ctx.requestedBy() != null) MDC.put("requestedBy", ctx.requestedBy());
        try {
            callWithContext(ctx, () -> chain.doFilter(req, res));
        } finally {
            MDC_KEYS.forEach(MDC::remove);
        }
    }

    @FunctionalInterface
    private interface FilterBody { void run() throws IOException, ServletException; }

    /** Runs the body with ctx bound, keeping its checked exceptions (call() would widen them to Exception). */
    private static void callWithContext(RequestContext ctx, FilterBody body) throws IOException, ServletException {
        try {
            ScopedValue.where(RequestContextHolder.CONTEXT, ctx).call(() -> { body.run(); return null; });
        } catch (IOException | ServletException | RuntimeException e) {
            throw e;
        } catch (Exception e) {                                              // unreachable
            throw new IllegalStateException(e);
        }
    }
}
```

```java
/** Carries the submitter's RequestContext to the worker thread. No-op when none is bound. */
@Component @Order(0)
class RequestContextInterceptor implements TaskInterceptor {
    @Override public Runnable intercept(Runnable task) {
        if (!RequestContextHolder.CONTEXT.isBound()) return task;          // nothing to propagate
        RequestContext ctx = RequestContextHolder.CONTEXT.get();            // captured on submitting thread
        return () -> ScopedValue.where(RequestContextHolder.CONTEXT, ctx).run(task);   // bound on worker
    }
}
```

```java
@Component
@RequiredArgsConstructor
class RequestContextPropagator implements ClientHttpRequestInterceptor {
    private final ServiceIdentityProperties identity;                     // app.service.name
    @Override
    public ClientHttpResponse intercept(HttpRequest request, byte[] body, ClientHttpRequestExecution execution)
            throws IOException {
        var h = request.getHeaders();
        h.set(ContextHeaders.SOURCE_SYSTEM, identity.name());                // J-HDR-09: we are the caller now
        RequestContextHolder.current().ifPresent(ctx -> {
            h.set(ContextHeaders.REQUEST_ID, ctx.requestId());
            if (ctx.tenantId() != null) h.set(ContextHeaders.TENANT_ID, ctx.tenantId());
            if (ctx.requestedBy() != null) h.set(ContextHeaders.REQUESTED_BY, ctx.requestedBy());
        });
        return execution.execute(request, body);
    }
}
```

```java
@Validated
@ConfigurationProperties(prefix = "app.service")
public record ServiceIdentityProperties(@NotBlank @Pattern(regexp = "[a-z][a-z0-9-]{1,63}") String name) {}
// application.yaml →  app.service.name: ${spring.application.name}
```

## Example — J-CTX-05: no manual propagation

```java
// ❌ raw executor (context lost) or manual re-binding at the call site
try (var ex = Executors.newVirtualThreadPerTaskExecutor()) { ex.submit(() -> audit.record(RequestContextHolder.require())); }
ex.submit(() -> ScopedValue.where(KEY, ctx).run(() -> audit.record(ctx)));

// ✅ interceptor-aware executor: context is just there
try (var ex = executors.newScoped()) { ex.submit(() -> audit.record(RequestContextHolder.require())); }
```

## Review checklist

- [ ] J-CTX-02/04 `RequestIdFilter` runs first. `RequestContextFilter` runs after security and binds with `ScopedValue`.
- [ ] J-CTX-03 Only the `context` package references `RequestContextHolder.CONTEXT`.
- [ ] J-CTX-05 No manual `ScopedValue.where` at call sites. Work goes through `VirtualThreadExecutors`.
- [ ] J-CTX-06 Propagator registered for all outbound clients and sets our own source system.
- [ ] J-CTX-07 MDC keys set and cleared in try/finally.
- [ ] J-CTX-09 Resolution errors become `ProblemDetail` (400/403).
