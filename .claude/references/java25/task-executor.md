---
id: java25/task-executor
title: Task Executor & Interceptors
code: EXEC
load_when: scaffolding a service, submitting work to another thread, or adding a cross-thread concern (context, MDC, security, metrics)
related: [java25/concurrency, java25/context-propagation, java25/observability]
---

# Task Executor & Interceptors

All application threads come from one executor abstraction: an `InterceptingExecutorService` that
runs every task on a **virtual thread** and passes it through an ordered chain of
`TaskInterceptor`s. Cross-thread concerns such as request context, MDC and security context are
written once as interceptors, so callers never propagate anything by hand.

```
caller thread                                             worker (virtual) thread
─────────────                                             ───────────────────────
executor.submit(task)
  └─ execute(task)
       ├─ RequestContextInterceptor.intercept()  ── captures RequestContext ─┐
       ├─ MdcInterceptor.intercept()             ── captures MDC map ───────┐│
       └─ delegate.execute(wrapped) ───────────────────────────────────────▶││ bind RequestContext (ScopedValue)
                                                                            │└▶ restore MDC
                                                                            └──▶ task.run()
```

## Rules

| ID | Level | Rule |
|---|---|---|
| J-EXEC-01 | MUST | Get executors only from `VirtualThreadExecutors` (`newScoped()`) or inject the shared `taskExecutor` bean. |
| J-EXEC-02 | MUST NOT | Call `Executors.new*`, `new Thread`, `Thread.ofVirtual().start`, or `CompletableFuture.*Async` **without** an executor argument in application code. These bypass the interceptors, and context is lost. |
| J-EXEC-03 | MUST | Implement every cross-thread concern as a `TaskInterceptor` bean. Never propagate at call sites. |
| J-EXEC-04 | MUST | `intercept()` runs on the **submitting** thread: capture state there. The returned `Runnable` runs on the **worker** thread: bind state there and undo it in `finally`. |
| J-EXEC-05 | MUST | Interceptors are cheap, never throw from `intercept()`, and return the task unchanged when there is nothing to propagate. |
| J-EXEC-06 | MUST | Order interceptors with `@Order` (lower = outer wrapper): request context `0`, MDC `10`, security context `20` (`authentication.md`), others `≥ 100`. |
| J-EXEC-07 | MUST | Use `newScoped()` in try-with-resources for fan-out within one operation. Use the shared `taskExecutor` only for fire-and-forget / `@Async`. |
| J-EXEC-08 | MUST NOT | Shut down the shared `taskExecutor` from application code. Spring closes it on shutdown. |
| J-EXEC-09 | MUST | Unit test every new interceptor for both "value present" and "nothing bound". |

## Template — `common/concurrent/TaskInterceptor.java`

```java
package {{base.package}}.common.concurrent;

/**
 * Decorates a task at submission time.
 * {@link #intercept} is called on the submitting thread; the returned task runs on the worker thread.
 */
@FunctionalInterface
public interface TaskInterceptor {
    Runnable intercept(Runnable task);
}
```

## Template — `common/concurrent/InterceptingExecutorService.java`

```java
package {{base.package}}.common.concurrent;

/**
 * ExecutorService that applies a chain of {@link TaskInterceptor}s to every task.
 * submit/invokeAll/invokeAny all funnel through {@link #execute}, so every entry point is intercepted.
 */
public final class InterceptingExecutorService extends AbstractExecutorService {

    private final ExecutorService delegate;
    private final List<TaskInterceptor> interceptors;
    public InterceptingExecutorService(ExecutorService delegate, List<TaskInterceptor> interceptors) {
        this.delegate = Objects.requireNonNull(delegate, "delegate");
        this.interceptors = List.copyOf(interceptors);
    }
    @Override
    public void execute(Runnable command) {
        Runnable task = command;
        for (var interceptor : interceptors.reversed()) {    // first interceptor ends up outermost
            task = interceptor.intercept(task);
        }
        delegate.execute(task);
    }
    @Override public void shutdown() { delegate.shutdown(); }
    @Override public List<Runnable> shutdownNow() { return delegate.shutdownNow(); }
    @Override public boolean isShutdown() { return delegate.isShutdown(); }
    @Override public boolean isTerminated() { return delegate.isTerminated(); }
    @Override
    public boolean awaitTermination(long timeout, TimeUnit unit) throws InterruptedException {
        return delegate.awaitTermination(timeout, unit);
    }
}
```

## Template — `common/concurrent/VirtualThreadExecutors.java`

```java
package {{base.package}}.common.concurrent;

/** Creates interceptor-aware, virtual-thread-per-task executors. */
@Component
public class VirtualThreadExecutors {

    private final List<TaskInterceptor> interceptors;
    private final ThreadFactory threadFactory = Thread.ofVirtual().name("app-vt-", 0).factory();
    VirtualThreadExecutors(ObjectProvider<TaskInterceptor> interceptors) {
        this.interceptors = interceptors.orderedStream().toList();   // honours @Order
    }
    /** New executor for one unit of work. Always use in try-with-resources. */
    public ExecutorService newScoped() {
        return new InterceptingExecutorService(Executors.newThreadPerTaskExecutor(threadFactory), interceptors);
    }
}
```

## Template — `config/ExecutorConfig.java`

```java
package {{base.package}}.config;

@Configuration(proxyBeanMethods = false)
@EnableAsync
class ExecutorConfig {

    /** Shared executor for fire-and-forget work and @Async methods. */
    @Bean(name = "taskExecutor", destroyMethod = "close")
    ExecutorService taskExecutor(VirtualThreadExecutors executors) {
        return executors.newScoped();
    }
}
```

## Template — `context/MdcInterceptor.java`

```java
package {{base.package}}.context;

@Component
@Order(10)
class MdcInterceptor implements TaskInterceptor {

    @Override
    public Runnable intercept(Runnable task) {
        Map<String, String> captured = MDC.getCopyOfContextMap();          // submitting thread
        if (captured == null || captured.isEmpty()) return task;            // J-EXEC-05
        return () -> {                                                      // worker thread
            Map<String, String> previous = MDC.getCopyOfContextMap();
            MDC.setContextMap(captured);
            try {
                task.run();
            } finally {
                if (previous == null) MDC.clear(); else MDC.setContextMap(previous);
            }
        };
    }
}
```

`RequestContextInterceptor` (order `0`) is defined in `context-propagation.md`, and `SecurityContextInterceptor`
(order `20`) in `authentication.md`.

## Adding a new interceptor (checklist for agents)

1. Create a class implementing `TaskInterceptor`, annotated `@Component @Order(n)` with n ≥ 100.
2. In `intercept()`, capture from the current thread. Return `task` unchanged if there's nothing to capture.
3. In the returned lambda, bind → `try { task.run(); } finally { unbind/restore }`.
4. Add the two unit tests (J-EXEC-09).

## Template — interceptor test (place in the `context` test package: `CONTEXT` is package-private)

```java
class RequestContextInterceptorTest {

    private final ExecutorService executor = new InterceptingExecutorService(
            Executors.newVirtualThreadPerTaskExecutor(), List.of(new RequestContextInterceptor()));
    @AfterEach
    void close() { executor.close(); }
    @Test
    @DisplayName("worker thread sees the submitter's RequestContext")
    void propagates() throws Exception {
        var ctx = new RequestContext("req-1", "order-service", "tenant-1", "user-1");
        Future<Optional<RequestContext>> seen = ScopedValue.where(RequestContextHolder.CONTEXT, ctx)
                .call(() -> executor.submit(RequestContextHolder::current));
        assertThat(seen.get(1, TimeUnit.SECONDS)).contains(ctx);
    }
    @Test
    @DisplayName("no context bound → task runs without one")
    void noContext() throws Exception {
        assertThat(executor.submit(RequestContextHolder::current).get(1, TimeUnit.SECONDS)).isEmpty();
    }
}
```

## Review checklist

- [ ] J-EXEC-01/02 No `Executors.new*`, raw threads, or executor-less `*Async` calls in app code.
- [ ] J-EXEC-03 No manual context/MDC copying at call sites.
- [ ] J-EXEC-04 Interceptors capture in `intercept()` and restore in `finally`.
- [ ] J-EXEC-06 Every interceptor has an explicit `@Order`.
- [ ] J-EXEC-07 Fan-out uses `newScoped()` in try-with-resources.
- [ ] J-EXEC-09 Each interceptor has both tests.
