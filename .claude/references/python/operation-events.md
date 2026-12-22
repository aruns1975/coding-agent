---
id: python/operation-events
title: Operation Events — @publish_outcome
code: EVT
load_when: a service method or retryable step must announce success/failure; adding audit, notification or metrics listeners
related: [python/operation-events-infra, python/retry, python/error-handling, python/async-concurrency]
---

# Operation Events — @publish_outcome

The Python counterpart of `java25/operation-events.md`. Decorate an async service method with
`@publish_outcome("<Prefix>")` and it publishes an event when it finishes. On success the event carries
the return value; on failure it carries the exception and its retryability. Parameters annotated
`Annotated[T, EventKey("name")]` identify the operation. The `RequestContext` is attached
automatically, and `operation` is bound to the logs. New behaviour is added as a listener **without
touching the method**. The machinery is in `operation-events-infra.md`.

| Event | Name | When | Carries |
|---|---|---|---|
| `OperationSucceeded` | `<Prefix>Succeeded` | method returned (after commit) | keys, `result`, `duration_s` |
| `OperationFailed` | `<Prefix>Failed` | method raised (after retries, after rollback) | keys, `error`, `retryable`, `duration_s` |
| `OperationAttemptFailed` | `<Prefix>AttemptFailed` | each failed attempt of a `@retryable_step` | keys, `attempt`, `error` |

Events are not stored or queued. Synchronous listeners run inline. Background listeners run as
tracked tasks and finish after the method returns.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-EVT-01 | MUST | Publish outcomes only with `@publish_outcome`. Never call `bus.publish` for success/failure by hand. |
| PY-EVT-02 | MUST | The prefix is `<Entity><Action>` in PascalCase (`EmployeeUpdate`, `FundTransfer`), unique per method, and the same name a Java service would use. |
| PY-EVT-03 | MUST | Mark the entity ID with `EventKey(name, log=True)`, plus any data listeners need (`log=False`). Key names are camelCase and stable. |
| PY-EVT-04 | MUST | Rely on the bound `RequestContext` for tenant, request ID, source system and requested-by. Consumers and jobs bind one first (PY-CTX-09). |
| PY-EVT-05 | MUST NOT | Mark secrets, credentials or card data with `EventKey`, or return them with `include_result=True`. |
| PY-EVT-06 | MUST | Decorated functions are `async` methods of service or step classes, called through the instance. |
| PY-EVT-07 | MUST | Listeners take the concrete event type and filter by `name=`: `@bus.listener(OperationSucceeded, name="EmployeeUpdateSucceeded")`. |
| PY-EVT-08 | MUST | Listeners that do I/O use `background=True`. Synchronous listeners only do in-memory work, because they add their time to the business call. |
| PY-EVT-09 | MUST NOT | Let a listener change the business outcome (the bus swallows listener errors), or mutate `result`/`keys`. |
| PY-EVT-10 | MUST | Events are in-process and best-effort. For guaranteed cross-service delivery, use a transactional outbox, not a listener that sends to Kafka. |
| PY-EVT-11 | MUST | Test both outcomes of every decorated method with `bus.recording()`. Retryable steps also assert the `AttemptFailed` events. |
| PY-EVT-12 | MUST | Only use-case methods (`<feature>/service.py`) and retryable steps (`<feature>/steps.py`) are decorated. Never routers, repositories, clients, models or per-item functions in a loop. `test_event_rules` enforces this. |
| PY-EVT-13 | MUST | A background listener that calls a database or external system sets `concurrency=` to what that system can take (default 10). |
| PY-EVT-14 | MUST | Set `include_result=False` when the return value is large (lists, pages, files) or no listener needs it. Listeners reload by ID. |
| PY-EVT-15 | MUST | If a background listener cannot keep up over time, move the work to the outbox or a queue. The semaphore protects the downstream, but waiting tasks still hold their events in memory. |
| PY-EVT-16 | SHOULD | Alert on the `event_listener_backlog` gauge, so a growing backlog shows up before memory does. |

## Example — decorate, then listen

```python
class EmployeeService:
    @publish_outcome("EmployeeUpdate")                         # outermost (PY-EVTI-01)
    @requires(role="HR_ADMIN")
    async def update(self,
                     employee_id: Annotated[UUID, EventKey("employeeId", log=True)],   # IDs may be logged
                     request: Annotated[UpdateEmployeeRequest, EventKey("employee")],  # payload: never logged
                     ) -> Employee: ...


@bus.listener(OperationSucceeded, name="EmployeeUpdateSucceeded", background=True, concurrency=10)
async def audit_employee_update(event: OperationSucceeded) -> None:
    await audit_log.record(event.context.tenant_id, event.context.key("employeeId"), event.result)
```

Register listener modules on import from `main.py` (`import {{package}}.employee.listeners  # noqa: F401`).

## Template — tests (PY-EVT-11/12)

```python
async def test_publishes_succeeded_with_keys(service: EmployeeService) -> None:
    with bus.recording() as events:
        updated = await service.update(EMPLOYEE_ID, REQUEST)
    [event] = [e for e in events if isinstance(e, OperationSucceeded)]
    assert event.name == "EmployeeUpdateSucceeded"
    assert event.context.key("employeeId") == EMPLOYEE_ID
    assert event.result == updated


def test_event_rules() -> None:
    """PY-EVT-12: import every module, then check where @publish_outcome is used."""
    package = importlib.import_module("{{package}}")
    for module in pkgutil.walk_packages(package.__path__, "{{package}}."):
        importlib.import_module(module.name)
    offenders = [q for q in PUBLISHED_OPERATIONS if q.split(".")[-3] not in {"service", "steps"}]
    assert not offenders, f"@publish_outcome outside service/steps modules: {offenders}"
```

`q.split(".")[-3]` is the module name for a method `pkg.feature.service.Class.method`.

## Review checklist

- [ ] PY-EVT-01/02 Outcomes use `@publish_outcome` with an `<Entity><Action>` prefix.
- [ ] PY-EVT-03/05 The entity ID is an `EventKey(…, log=True)`. No secrets in keys or results.
- [ ] PY-EVT-07/08 Listeners filter by `name`. I/O listeners are `background=True`.
- [ ] PY-EVT-12 Decorated only in `service.py`/`steps.py`. `test_event_rules` passes.
- [ ] PY-EVT-13/14 Background listeners set `concurrency`. Large results use `include_result=False`.
