---
id: java25/operation-events-infra
title: Operation Events — Infrastructure
code: EVTI
load_when: scaffolding a service, or changing the @PublishOutcome machinery itself (not needed to use it)
related: [java25/operation-events, java25/observability, java25/retry]
---

# Operation Events — Infrastructure

The one-time machinery behind `@PublishOutcome` (`operation-events.md`). It lives in
`{{base.package}}.common.events` and is created once per service. Feature code only uses the
annotations and listens to the events.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-EVTI-01 | MUST | The advisor has `Ordered.HIGHEST_PRECEDENCE` and the infrastructure role, so it wraps `@Transactional` and `@Retryable`. Outcomes fire after commit/rollback and after all retries. |
| J-EVTI-02 | MUST | `RetryAttemptPublisher` and `OperationOutcomeLogger` stay synchronous. They read the caller's scope and MDC. |
| J-EVTI-03 | MUST | A publish failure is logged and swallowed. It never replaces the method's result or exception. |
| J-EVTI-04 | MUST NOT | Change these classes for a single feature. Feature needs are met with listeners. |
| J-EVTI-05 | MUST | `@EnableResilientMethods` (`ResilienceConfig`, `retry.md`) is present. It powers both `@Retryable` and the listeners' `@ConcurrencyLimit`. |

## Template — annotations and events (package `{{base.package}}.common.events`)

```java
@Target(ElementType.METHOD) @Retention(RetentionPolicy.RUNTIME) @Documented
public @interface PublishOutcome {
    /** Event-name prefix: "EmployeeUpdate" → EmployeeUpdateSucceeded / …Failed / …AttemptFailed. */
    String value();
    /** Put the return value in OperationSucceeded.result (J-EVT-05). */
    boolean includeResult() default true;
}

@Target(ElementType.PARAMETER) @Retention(RetentionPolicy.RUNTIME) @Documented
public @interface EventKey {
    /** Key name in OperationContext.keys, e.g. "employeeId". */
    String value();
    /** Also write it on outcome log lines. Opaque IDs only (J-OBS-17). */
    boolean log() default false;
}
public record OperationContext(String operation, Map<String, @Nullable Object> keys, Set<String> loggedKeys,
                               @Nullable RequestContext request) {
    public @Nullable Object key(String name) { return keys.get(name); }
    public @Nullable String tenantId() { return request == null ? null : request.tenantId(); }
    static OperationContext of(String operation, Method method, @Nullable Object[] args) {
        var keys = new LinkedHashMap<String, @Nullable Object>();
        var logged = new HashSet<String>();
        Parameter[] params = method.getParameters();
        for (int i = 0; i < params.length; i++) {
            EventKey key = params[i].getAnnotation(EventKey.class);
            if (key == null) continue;
            keys.put(key.value(), args[i]);
            if (key.log()) logged.add(key.value());
        }
        return new OperationContext(operation, Collections.unmodifiableMap(keys), Set.copyOf(logged),
                RequestContextHolder.current().orElse(null));
    }
}
public sealed interface OperationEvent permits OperationSucceeded, OperationFailed, OperationAttemptFailed {
    OperationContext context();
    String outcome();
    Instant occurredAt();
    default String name() { return context().operation() + outcome(); }
}
public record OperationSucceeded(OperationContext context, @Nullable Object result, Duration duration, Instant occurredAt)
        implements OperationEvent { public String outcome() { return "Succeeded"; } }
public record OperationFailed(OperationContext context, Throwable error, boolean retryable, Duration duration, Instant occurredAt)
        implements OperationEvent { public String outcome() { return "Failed"; } }
public record OperationAttemptFailed(OperationContext context, int attempt, Throwable error, Instant occurredAt)
        implements OperationEvent { public String outcome() { return "AttemptFailed"; } }
```

## Template — interceptor, advisor and retry bridge

```java
@Slf4j @RequiredArgsConstructor
final class PublishOutcomeInterceptor implements MethodInterceptor {
    /** The running operation, so retry attempts can be attributed to it. */
    static final ScopedValue<OperationScope> CURRENT = ScopedValue.newInstance();
    record OperationScope(OperationContext context, AtomicInteger failedAttempts) {}
    private final ApplicationEventPublisher publisher;

    @Override
    public @Nullable Object invoke(MethodInvocation invocation) throws Throwable {
        Method method = AopUtils.getMostSpecificMethod(invocation.getMethod(),
                AopUtils.getTargetClass(Objects.requireNonNull(invocation.getThis())));
        PublishOutcome spec = Objects.requireNonNull(method.getAnnotation(PublishOutcome.class));
        var scope = new OperationScope(OperationContext.of(spec.value(), method, invocation.getArguments()), new AtomicInteger());
        long start = System.nanoTime();
        String outer = MDC.get("operation");
        MDC.put("operation", spec.value());                           // J-OBS-03: every line inside carries it
        try {
            Object result = ScopedValue.where(CURRENT, scope).call(invocation::proceed);
            publish(new OperationSucceeded(scope.context(), spec.includeResult() ? result : null, since(start), Instant.now()));
            return result;
        } catch (Throwable error) {                                    // rethrown unchanged
            publish(new OperationFailed(scope.context(), error, Failures.isRetryable(error), since(start), Instant.now()));
            throw error;
        } finally {
            if (outer == null) MDC.remove("operation"); else MDC.put("operation", outer);   // nested operations
        }
    }
    private void publish(OperationEvent event) {
        try { publisher.publishEvent(event); }
        catch (RuntimeException e) { log.warn("Listener failed for {}", event.name(), e); }   // J-EVT-09
    }
    private static Duration since(long start) { return Duration.ofNanos(System.nanoTime() - start); }
}
```

```java
@Configuration(proxyBeanMethods = false)
class OperationEventsConfig {
    @Bean @Role(BeanDefinition.ROLE_INFRASTRUCTURE)         // seen by Spring's infrastructure auto-proxy creator
    static Advisor publishOutcomeAdvisor(ApplicationEventPublisher publisher) {
        var advisor = new DefaultPointcutAdvisor(AnnotationMatchingPointcut.forMethodAnnotation(PublishOutcome.class),
                new PublishOutcomeInterceptor(publisher));
        advisor.setOrder(Ordered.HIGHEST_PRECEDENCE);         // outermost: outside @Transactional and @Retryable
        return advisor;
    }
}

/** Turns Spring's MethodRetryEvent (one per failed @Retryable attempt) into OperationAttemptFailed. */
@Component @RequiredArgsConstructor
class RetryAttemptPublisher {
    private final ApplicationEventPublisher publisher;
    @EventListener                                            // must stay synchronous: reads the caller's scope
    void onRetry(MethodRetryEvent event) {
        if (event.isRetryAborted() || !PublishOutcomeInterceptor.CURRENT.isBound()) return;
        var scope = PublishOutcomeInterceptor.CURRENT.get();
        publisher.publishEvent(new OperationAttemptFailed(scope.context(),
                scope.failedAttempts().incrementAndGet(), event.getFailure(), Instant.now()));
    }
}
```

## Review checklist

- [ ] J-EVTI-01 Advisor order and role are unchanged.
- [ ] J-EVTI-02 Bridge and outcome logger are not `@Async`.
- [ ] J-EVTI-05 `ResilienceConfig` exists.
