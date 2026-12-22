---
id: python/retry
title: Retry — Step-level @retryable_step with Backoff
code: RETRY
load_when: calling a database, HTTP service, Kafka, queue or cache that can fail transiently; adding retries
related: [python/error-handling, python/operation-events, python/persistence, python/async-concurrency]
---

# Retry — Step-level @retryable_step with Backoff

The Python counterpart of `java25/retry.md`. Retry the **step** that failed, never the business
operation around it. A step is one call to an external system (HTTP, Kafka, queue, cache) or one
database transaction. `@retryable_step(policy)` wraps tenacity with exponential backoff and jitter.
Whether a failure is worth retrying is decided by `is_retryable` (`error-handling.md`).

```
transfer_fund(...)                    ← business method: NOT retried, @publish_outcome("FundTransfer")
 ├─ validate                          ← no I/O, never retried
 ├─ ledger.post(instruction)          ← step: @retryable_step(DB_TRANSACTION), one transaction
 └─ notifier.transfer_posted(...)     ← step: @retryable_step(HTTP_REQUEST_PATH), one HTTP call
```

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-RETRY-01 | MUST | Retry only with `@retryable_step` from `common/retry.py`. No hand-written loops, and no bare `@tenacity.retry` in feature code. |
| PY-RETRY-02 | MUST | Decorate only **step** methods in `<feature>/steps.py`: one external call, or one database transaction. Never a use-case method, router or listener. |
| PY-RETRY-03 | MUST | For the database, the step is the **transaction**. The step opens its own: `async with self._sessions.begin() as session:`. Each attempt gets a fresh transaction. |
| PY-RETRY-04 | MUST NOT | Use the request-scoped session inside a retryable DB step, or leave uncommitted writes in the request session when calling one. A use case that uses DB steps does all its writes inside steps. |
| PY-RETRY-05 | MUST | The retry decision is `is_retryable` (PY-ERR-09). Don't pass custom exception lists. |
| PY-RETRY-06 | MUST | Use one of the named `RetryPolicy` constants from the policy table. Don't build ad-hoc policies in feature code. |
| PY-RETRY-07 | MUST | The worst-case total (attempts × timeout + all delays) must fit within the caller's deadline. |
| PY-RETRY-08 | MUST | Retried steps are idempotent: naturally, or through an idempotency key created **once, outside the step**, and passed in. |
| PY-RETRY-09 | MUST NOT | Nest retries: a retryable step must not call another one. |
| PY-RETRY-10 | MUST | Decorator order is `@publish_outcome` (outermost) and then `@retryable_step`, so each failed attempt emits `<Prefix>AttemptFailed` and the end emits one `Succeeded`/`Failed`. |
| PY-RETRY-11 | MUST | Test each step for three cases: retried then succeeds; non-retryable not retried; stops after `max_retries`. Tests patch the policy's delays to zero. |

### Policy table (PY-RETRY-06)

Total attempts = 1 + `max_retries`. Delays grow ×2 up to `max_delay`, each plus up to `jitter` seconds.

| Constant | Step kind | `max_retries` | `delay` s | `max_delay` s | `jitter` s |
|---|---|---|---|---|---|
| `DB_TRANSACTION` | DB transaction | 3 | 0.1 | 1.0 | 0.05 |
| `HTTP_REQUEST_PATH` | HTTP call on a request path | 2 | 0.2 | 1.0 | 0.1 |
| `MESSAGING` | Kafka / queue / cache | 4 | 0.2 | 3.0 | 0.1 |
| `BACKGROUND` | background job / consumer step | 5 | 0.5 | 10.0 | 0.25 |

## Template — `common/retry.py`

```python
"""Step-level retries with exponential backoff and jitter."""

import functools
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import ParamSpec, TypeVar

from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from {{package}}.common.errors import is_retryable
from {{package}}.common.events import report_attempt_failure

P = ParamSpec("P")
R = TypeVar("R")


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_retries: int
    delay: float
    max_delay: float
    jitter: float


DB_TRANSACTION = RetryPolicy(3, 0.1, 1.0, 0.05)
HTTP_REQUEST_PATH = RetryPolicy(2, 0.2, 1.0, 0.1)
MESSAGING = RetryPolicy(4, 0.2, 3.0, 0.1)
BACKGROUND = RetryPolicy(5, 0.5, 10.0, 0.25)


def retryable_step(policy: RetryPolicy) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorate(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            retrying = AsyncRetrying(
                retry=retry_if_exception(is_retryable),
                stop=stop_after_attempt(policy.max_retries + 1),
                wait=wait_exponential_jitter(
                    initial=policy.delay, max=policy.max_delay, jitter=policy.jitter
                ),
                reraise=True,                                   # callers see the original exception
            )
            async for attempt in retrying:
                with attempt:
                    try:
                        return await fn(*args, **kwargs)
                    except Exception as exc:
                        await report_attempt_failure(exc)       # → <Prefix>AttemptFailed
                        raise
            raise AssertionError("unreachable")                 # tenacity either returns or re-raises
        return wrapper
    return decorate
```

## Template — database step and external step (`<feature>/steps.py`)

```python
class AccountLedger:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    @publish_outcome("LedgerPosting")
    @retryable_step(DB_TRANSACTION)
    async def post(self, transfer: Annotated[TransferInstruction, EventKey("transferId", log=True)]) -> TransferReceipt:
        async with self._sessions.begin() as session:              # PY-RETRY-03: one transaction per attempt
            entries = LedgerRepository(session)
            if await entries.exists(transfer.transfer_id):         # PY-RETRY-08: an earlier attempt committed
                return TransferReceipt.of(transfer)
            source = await AccountRepository(session).get_for_update(transfer.source_account)
            destination = await AccountRepository(session).get_for_update(transfer.destination_account)
            source.debit(transfer.amount)                          # BUSINESS_RULE_VIOLATED → not retried
            destination.credit(transfer.amount)
            entries.add_pair(transfer, source, destination)
            return TransferReceipt.of(transfer)


class TransferNotifier:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    @publish_outcome("TransferNotification")
    @retryable_step(HTTP_REQUEST_PATH)
    async def transfer_posted(self, transfer_id: Annotated[UUID, EventKey("transferId", log=True)],
                              receipt: TransferReceipt) -> None:
        response = await self._http.post("/api/v1/notifications", json=receipt.model_dump(mode="json"),
                                         headers={"Idempotency-Key": str(transfer_id)})
        response.raise_for_status()                                # HTTPStatusError → classified by is_retryable
```

The use case (`service.py`) creates the `transfer_id` once, then calls `ledger.post(...)` and
`notifier.transfer_posted(...)`. It is decorated with `@publish_outcome("FundTransfer")` and is never
retried.

## Template — step test (PY-RETRY-11)

```python
@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("{{package}}.common.retry.wait_exponential_jitter", lambda **_: wait_none())


async def test_retries_transient_failure_then_succeeds(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post("/api/v1/notifications").mock(
        side_effect=[httpx.ConnectError("reset"), httpx.Response(204)])
    await notifier.transfer_posted(TRANSFER_ID, RECEIPT)
    assert route.call_count == 2


async def test_does_not_retry_client_error(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post("/api/v1/notifications").mock(return_value=httpx.Response(400))
    with pytest.raises(httpx.HTTPStatusError):
        await notifier.transfer_posted(TRANSFER_ID, RECEIPT)
    assert route.call_count == 1


async def test_gives_up_after_max_retries(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.post("/api/v1/notifications").mock(side_effect=httpx.ConnectError("reset"))
    with pytest.raises(httpx.ConnectError):
        await notifier.transfer_posted(TRANSFER_ID, RECEIPT)
    assert route.call_count == 1 + HTTP_REQUEST_PATH.max_retries
```

## Review checklist

- [ ] PY-RETRY-01/02 `@retryable_step` only in `steps.py`, never on use cases.
- [ ] PY-RETRY-03/04 DB steps open their own transaction. No request-session writes around them.
- [ ] PY-RETRY-06/07 Named policies only. They fit the caller's deadline.
- [ ] PY-RETRY-08 Non-idempotent steps take a key created outside the step.
- [ ] PY-RETRY-10 `@publish_outcome` is above `@retryable_step`.
- [ ] PY-RETRY-11 The three retry tests exist.
