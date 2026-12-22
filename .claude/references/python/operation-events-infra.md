---
id: python/operation-events-infra
title: Operation Events — Infrastructure
code: EVTI
load_when: scaffolding a service, or changing the @publish_outcome machinery itself (not needed to use it)
related: [python/operation-events, python/retry, python/observability]
---

# Operation Events — Infrastructure

The one-time machinery behind `@publish_outcome` (`operation-events.md`), in
`{{package}}/common/events.py`. Python has no application-event framework, so this file provides a
small in-process `EventBus`. Feature code only uses the decorator, `EventKey` and `bus.listener`.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-EVTI-01 | MUST | `@publish_outcome` is the **outermost** decorator, above `@requires` and `@retryable_step`. Outcomes then fire once, after authorisation, all retries and the transaction. |
| PY-EVTI-02 | MUST | A listener failure is logged and swallowed by the bus. It never replaces the method's result or exception. `CancelledError` always propagates. |
| PY-EVTI-03 | MUST | Background listeners run as tasks the bus tracks. `lifespan` awaits `bus.drain()` on shutdown, so in-flight work isn't dropped silently. |
| PY-EVTI-04 | MUST | `report_attempt_failure` is called by `retryable_step` for **every** failed attempt, so attempt numbers are exact. |
| PY-EVTI-05 | MUST NOT | Change this module for a single feature. Feature needs are met with listeners. |

## Template — `common/events.py`

Copy [templates/common/events.py](templates/common/events.py) to `src/{{package}}/common/events.py`
and replace `{{package}}`. It's about 200 lines; don't retype it. What it provides:

| Name | Kind | Purpose |
|---|---|---|
| `publish_outcome(prefix, *, include_result=True)` | decorator | publishes `OperationSucceeded` / `OperationFailed`, binds `operation` to logs |
| `EventKey(name, log=False)` | `Annotated` marker | marks parameters copied into `OperationContext.keys` |
| `OperationContext` | dataclass | `operation`, `keys`, `logged_keys`, `request` (`RequestContext`), `.key()`, `.tenant_id` |
| `OperationSucceeded` / `OperationFailed` / `OperationAttemptFailed` | dataclasses | the events; `.name` = prefix + outcome |
| `bus` (`EventBus`) | singleton | `.listener(type, name=, background=, concurrency=)`, `.publish`, `.drain()`, `.recording()` |
| `report_attempt_failure(error)` | function | called by `retryable_step` for every failed attempt |
| `PUBLISHED_OPERATIONS` | list | qualified names of decorated functions, for `test_event_rules` |
| `event_listener_backlog` | Prometheus gauge | background listener tasks still running (PY-EVT-16) |

How it works:
- The decorator stores an `_Scope` in a `ContextVar`, so retry attempts inside the call are
  attributed to the right operation. Nested operations restore the outer one on exit.
- Background listeners run in `asyncio.create_task`, which copies the context: request fields and
  `operation` stay on their log lines. Each listener's `Semaphore(concurrency)` bounds parallel work.
- Exceptions from listeners are logged (`event_listener_failed`) and swallowed. `CancelledError` is
  a `BaseException`, so it always propagates.


The outcome logger (one log line per outcome) is in `observability.md`.
