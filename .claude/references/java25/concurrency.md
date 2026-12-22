---
id: java25/concurrency
title: Concurrency — Virtual Threads, Fan-out, Gatherers
code: CONC
load_when: running work in parallel, async processing, locks, stream batching
related: [java25/task-executor, java25/context-propagation, java25/error-handling]
---

# Concurrency — Virtual Threads, Fan-out, Gatherers

Default to blocking code on virtual threads. It reads sequentially and scales like async code.
All extra threads come from the interceptor-aware executors in `task-executor.md`, so request
context and MDC follow the work automatically. Bound fan-out against downstreams and keep shared
mutable state to a minimum.

## Java 25 status of relevant features

| Feature | Status in 25 | Use in prod? |
|---|---|---|
| Virtual threads (JEP 444) | Final (21). No `synchronized` pinning since 24 (JEP 491) | ✅ |
| Stream gatherers (JEP 485) | Final (24) | ✅ — but see J-CONC-11 |
| Scoped values (JEP 506) | Final (25) | ✅ — see `context-propagation.md` |
| Structured concurrency (JEP 505) | **Preview** (5th) | ❌ unless an exception is approved (J-LANG-11) |

## Rules

| ID | Level | Rule |
|---|---|---|
| J-CONC-01 | MUST | Run request handling on virtual threads (`spring.threads.virtual.enabled: true`). |
| J-CONC-02 | MUST | For fan-out, use `VirtualThreadExecutors.newScoped()` in try-with-resources so tasks can't outlive the operation and interceptors apply (J-EXEC-01). |
| J-CONC-03 | MUST | Bound concurrency against downstream systems (`BoundedFanOut`, or a `Semaphore`). Virtual threads are cheap, but other services' capacity is not. |
| J-CONC-04 | MUST | Put a timeout on every blocking wait (`future.get(timeout)`, HTTP client timeouts, lock `tryLock(timeout)`). |
| J-CONC-05 | MUST NOT | Pool virtual threads or create fixed thread pools for I/O work. |
| J-CONC-06 | MUST NOT | Use `ThreadLocal` for request context or as a cache. Use `ScopedValue`. |
| J-CONC-07 | SHOULD | Prefer immutable data and message passing. Use `ConcurrentHashMap`/atomics before explicit locks. |
| J-CONC-08 | SHOULD | Use `ReentrantLock` for long critical sections that do I/O. Keep `synchronized` blocks short. |
| J-CONC-09 | MUST NOT | Use `parallelStream()` for I/O. It runs on the common ForkJoinPool and bypasses interceptors. |
| J-CONC-10 | MUST | Fail fast on fan-out: if one required subtask fails, cancel the rest (`shutdownNow()`) and propagate one error. |
| J-CONC-11 | MUST NOT | Use `Gatherers.mapConcurrent` for functions that need request context. It creates its own threads, which bypass the interceptors. Use `BoundedFanOut`. It is fine for context-free pure work. |

## Examples

### J-CONC-02/04/10 — Fan-out (context propagated automatically)

```java
@Service
@RequiredArgsConstructor
class ShipmentViewService {
    private final VirtualThreadExecutors executors;
    private final ShipmentClient shipments;
    private final TrackingClient tracking;

    ShipmentView load(String id) {
        try (var executor = executors.newScoped()) {                       // close() waits for all tasks
            Future<Shipment> shipment = executor.submit(() -> shipments.get(id));
            Future<List<Event>> events = executor.submit(() -> tracking.events(id));
            try {
                return new ShipmentView(shipment.get(2, TimeUnit.SECONDS), events.get(2, TimeUnit.SECONDS));
            } catch (TimeoutException | ExecutionException e) {
                executor.shutdownNow();                                     // J-CONC-10: interrupt the rest
                throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Could not load shipment view");
            } catch (InterruptedException e) {
                executor.shutdownNow();
                Thread.currentThread().interrupt();
                throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Interrupted");
            }
        }
    }
}
```

Inside `shipments.get(id)`, `RequestContextHolder.current()` and the MDC `requestId` are
available, and outbound calls carry the context headers. There's no manual wrapping.

### J-CONC-03 — Bounded fan-out over a list

```java
List<Quote> quotes = fanOut.map(carriers, 8, Duration.ofSeconds(3), c -> quoteClient.quote(c, lane));
```

### Gatherers for context-free work

```java
events.stream().gather(Gatherers.windowFixed(500)).forEach(batchPublisher::publish);   // batches of 500
readings.stream().gather(Gatherers.windowSliding(3)).map(Stats::avg).toList();         // moving window
```

### Structured concurrency (preview — reference only)

```java
// Requires --enable-preview. Not for production unless J-LANG-11 exception is approved.
// Forked subtasks inherit ScopedValue bindings automatically.
try (var scope = StructuredTaskScope.open()) {
    Subtask<Shipment> shipment = scope.fork(() -> shipments.get(id));
    Subtask<List<Event>> events = scope.fork(() -> tracking.events(id));
    scope.join();                                              // throws FailedException on first failure
    return new ShipmentView(shipment.get(), events.get());
}
```

## Template — `common/concurrent/BoundedFanOut.java`

```java
package {{base.package}}.common.concurrent;

@Component
@RequiredArgsConstructor
public class BoundedFanOut {

    private final VirtualThreadExecutors executors;

    /**
     * Applies {@code fn} to every input with at most {@code maxConcurrency} calls in flight.
     * Preserves order. Fails fast on the first error or when {@code timeout} elapses.
     */
    public <T, R> List<R> map(List<T> inputs, int maxConcurrency, Duration timeout, Function<T, R> fn) {
        var permits = new Semaphore(maxConcurrency);
        try (var executor = executors.newScoped()) {
            List<Future<R>> futures = inputs.stream()
                    .map(in -> executor.submit(() -> {
                        permits.acquire();
                        try {
                            return fn.apply(in);
                        } finally {
                            permits.release();
                        }
                    }))
                    .toList();

            long deadline = System.nanoTime() + timeout.toNanos();
            var results = new ArrayList<R>(futures.size());
            try {
                for (var future : futures) {
                    results.add(future.get(Math.max(0, deadline - System.nanoTime()), TimeUnit.NANOSECONDS));
                }
                return results;
            } catch (ExecutionException e) {
                executor.shutdownNow();
                if (e.getCause() instanceof ApplicationException ae) throw ae;
                throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Fan-out failed");
            } catch (TimeoutException e) {
                executor.shutdownNow();
                throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Fan-out timed out");
            } catch (InterruptedException e) {
                executor.shutdownNow();
                Thread.currentThread().interrupt();
                throw ApplicationException.of(ErrorType.DOWNSTREAM_UNAVAILABLE, "Interrupted");
            }
        }
    }
}
```

## Review checklist

- [ ] J-CONC-02 Fan-out uses `executors.newScoped()` in try-with-resources.
- [ ] J-CONC-03 Calls to downstreams have an explicit concurrency bound.
- [ ] J-CONC-04 Every blocking wait has a timeout.
- [ ] J-CONC-06 No `ThreadLocal` introduced.
- [ ] J-CONC-09/11 No `parallelStream()` for I/O. No `mapConcurrent` with context-dependent functions.
