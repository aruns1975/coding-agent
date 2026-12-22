---
id: java25/operation-events
title: Operation Events — @PublishOutcome
code: EVT
load_when: a service method or retryable step must announce success/failure; adding audit, notification or metrics listeners
related: [java25/operation-events-infra, java25/retry, java25/error-handling, java25/task-executor]
---

# Operation Events — @PublishOutcome

Annotate a method with `@PublishOutcome("<Prefix>")` and it publishes a Spring application event when
it finishes. On success the event carries the return value. On failure it carries the exception and
its retryability. Parameters marked `@EventKey` identify the operation and its data. The
`RequestContext` (tenant, request ID, source system, requested-by) is attached automatically, and
`operation` is put in the log MDC. New behaviour (audit, notifications, metrics) is added as a
listener **without touching the method**. Outcomes are logged by `OperationOutcomeLogger` (`observability.md`).
The annotations, event types and interceptor are in `operation-events-infra.md`; features only use them.

Events are not stored or queued. Publishing is a synchronous call to the matching listeners, and an
event lives only until the last listener (or the last `@Async` listener task) has finished.

| Event | Name | When | Carries |
|---|---|---|---|
| `OperationSucceeded` | `<Prefix>Succeeded` | method returned (after commit) | keys, `result`, duration |
| `OperationFailed` | `<Prefix>Failed` | method threw (after retries, after rollback) | keys, `error`, `retryable`, duration |
| `OperationAttemptFailed` | `<Prefix>AttemptFailed` | each failed `@Retryable` attempt | keys, `attempt`, `error` |

All three carry an `OperationContext`: `operation` (prefix), `keys`, `loggedKeys` and the `RequestContext`.

## Rules

| ID | Level | Rule |
|---|---|---|
| J-EVT-01 | MUST | Publish outcomes only with `@PublishOutcome`. Never call `publishEvent` for success/failure by hand. |
| J-EVT-02 | MUST | The prefix is `<Entity><Action>` in PascalCase (`EmployeeUpdate`, `FundTransfer`, `LedgerPosting`). It is unique per method. |
| J-EVT-03 | MUST | Mark the entity ID with `@EventKey(value, log = true)`, plus any data listeners need (`log = false`). Key names are camelCase and stable, because listeners depend on them. |
| J-EVT-04 | MUST | Rely on the bound `RequestContext` for tenant, request ID, source system and requested-by. Consumers and jobs bind one first (J-CTX-10). Never pass them as `@EventKey`. |
| J-EVT-05 | MUST NOT | Mark secrets, credentials or card data with `@EventKey`. Don't return them from a method with `includeResult = true`. |
| J-EVT-06 | MUST | Annotated methods are public and called from another bean, because self-invocation bypasses the proxy. |
| J-EVT-07 | MUST | Listeners take the concrete event type and filter by name: `@EventListener(condition = "#event.name() == 'EmployeeUpdateSucceeded'")`. |
| J-EVT-08 | MUST | Listeners that do I/O are `@Async`. They run on the shared `taskExecutor`, and context propagates through its interceptors. Synchronous listeners only do in-memory work, because they add their time to the business call. |
| J-EVT-09 | MUST NOT | Let a listener change the business outcome. Publish failures are logged and swallowed by the interceptor. Listeners don't mutate `result` or `keys`. |
| J-EVT-10 | MUST | Events are in-process and best-effort. For guaranteed cross-service delivery, use a transactional outbox, not a listener that sends to Kafka. |
| J-EVT-11 | MUST | Test every annotated method for both outcomes with `@RecordApplicationEvents`. For a retryable step, also assert the `AttemptFailed` events. |
| J-EVT-12 | MUST | Use `@PublishOutcome` only on public use-case methods and retryable steps in the feature's `service` package. Never use it on controllers, repositories, clients, mappers, domain objects or per-item methods called in a loop. For a batch, annotate the batch operation. `EventRulesTest` enforces this. |
| J-EVT-13 | MUST | Every `@Async` listener that calls a database or external system also has `@ConcurrencyLimit(n)`, with `n` sized to what that system can take (start with 10). It throttles on the worker thread, so the business call never waits. |
| J-EVT-14 | MUST | Set `includeResult = false` when the return value is large (collections, pages, files, entity graphs) or no listener needs it. Listeners then reload by the ID in `keys`. |
| J-EVT-15 | MUST | If an async listener cannot keep up with the event rate over time, move the work to the outbox or a queue (J-EVT-10). `@ConcurrencyLimit` protects the downstream, but waiting tasks still hold their events in memory. |
| J-EVT-16 | SHOULD | Time async listeners (`@Observed(name = "event.listener")`) so a growing backlog shows up in metrics before it shows up in memory. |

## Example — annotate, then listen

```java
@PublishOutcome("EmployeeUpdate")
@Transactional
public Employee update(@EventKey(value = "employeeId", log = true) UUID employeeId,     // IDs may be logged
                       @EventKey("employee") UpdateEmployeeRequest request) { … }   // payload: never logged

@Component @RequiredArgsConstructor
class EmployeeAuditListener {
    private final AuditLog audit;
    @Async                                     // J-EVT-08: off the caller's thread
    @ConcurrencyLimit(10)                      // J-EVT-13: at most 10 concurrent writes to the audit store
    @Observed(name = "event.listener")         // J-EVT-16
    @EventListener(condition = "#event.name() == 'EmployeeUpdateSucceeded'")
    void onUpdated(OperationSucceeded event) {
        var employeeId = (UUID) event.context().key("employeeId");
        audit.record(event.context().tenantId(), employeeId, event.result());
    }
}
```

## Template — test (J-EVT-11)

```java
@SpringBootTest @RecordApplicationEvents
class EmployeeServiceEventsTest {
    @Autowired EmployeeService service;
    @Autowired ApplicationEvents events;
    @Test void publishesSucceededWithKeysAndResult() {
        Employee updated = service.update(EMPLOYEE_ID, REQUEST);
        assertThat(events.stream(OperationSucceeded.class)).singleElement().satisfies(e -> {
            assertThat(e.name()).isEqualTo("EmployeeUpdateSucceeded");
            assertThat(e.context().keys()).containsEntry("employeeId", EMPLOYEE_ID);
            assertThat(e.result()).isEqualTo(updated);
        });
    }
    @Test void publishesFailedOnError() { /* unknown id → one EmployeeUpdateFailed, retryable = false, no Succeeded */ }
}
```

## Template — `EventRulesTest` (J-EVT-06/12)

Uses `archunit-junit5`, the same dependency as `ConfigurationRulesTest`.

```java
@AnalyzeClasses(packages = "{{base.package}}", importOptions = ImportOption.DoNotIncludeTests.class)
class EventRulesTest {
    @ArchTest
    static final ArchRule publishOutcomeOnlyOnServiceMethods = methods()
            .that().areAnnotatedWith(PublishOutcome.class)
            .should().bePublic()
            .andShould().beDeclaredInClassesThat().resideInAPackage("..service..")
            .because("J-EVT-12: only use-case methods and retryable steps publish outcomes");
}
```

## Review checklist

- [ ] J-EVT-01/02 Outcomes use `@PublishOutcome` with an `<Entity><Action>` prefix.
- [ ] J-EVT-03/05 The entity ID is an `@EventKey(log = true)`. No secrets in keys or results.
- [ ] J-EVT-07/08/10 Listeners filter by `name()`, I/O listeners are `@Async`, guaranteed delivery uses an outbox.
- [ ] J-EVT-11 Success/failure (and `AttemptFailed`) tests exist.
- [ ] J-EVT-12 `@PublishOutcome` only on service use-case methods and steps. `EventRulesTest` passes.
- [ ] J-EVT-13/14 Async listeners that do I/O have `@ConcurrencyLimit`. Large results use `includeResult = false`.
