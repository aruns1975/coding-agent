"""Operation outcome events: @publish_outcome, EventKey, and the in-process EventBus."""

import asyncio
import functools
import inspect
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, ClassVar, ParamSpec, TypeVar, get_args, get_type_hints

import structlog
from prometheus_client import Gauge

from {{package}}.common.errors import is_retryable
from {{package}}.core.context import RequestContext, current_context

log = structlog.get_logger(__name__)
P = ParamSpec("P")
R = TypeVar("R")
E = TypeVar("E", bound="OperationEvent")
type Handler[T] = Callable[[T], Awaitable[None]]
BACKLOG = Gauge("event_listener_backlog", "Background listener tasks not yet finished")   # PY-EVT-16
PUBLISHED_OPERATIONS: list[str] = []                                                    # for EventRulesTest


@dataclass(frozen=True, slots=True)
class EventKey:
    name: str
    log: bool = False                       # PY-OBS-17: opaque IDs only


@dataclass(frozen=True, slots=True)
class OperationContext:
    operation: str
    keys: Mapping[str, object]
    logged_keys: frozenset[str]
    request: RequestContext | None

    def key(self, name: str) -> object | None:
        return self.keys.get(name)

    @property
    def tenant_id(self) -> str | None:
        return self.request.tenant_id if self.request else None


@dataclass(frozen=True, slots=True)
class OperationEvent:
    outcome: ClassVar[str]
    context: OperationContext
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC), kw_only=True)

    @property
    def name(self) -> str:                  # e.g. "EmployeeUpdateSucceeded"
        return self.context.operation + self.outcome


@dataclass(frozen=True, slots=True)
class OperationSucceeded(OperationEvent):
    outcome: ClassVar[str] = "Succeeded"
    result: object | None
    duration_s: float


@dataclass(frozen=True, slots=True)
class OperationFailed(OperationEvent):
    outcome: ClassVar[str] = "Failed"
    error: BaseException
    retryable: bool
    duration_s: float


@dataclass(frozen=True, slots=True)
class OperationAttemptFailed(OperationEvent):
    outcome: ClassVar[str] = "AttemptFailed"
    attempt: int
    error: BaseException


@dataclass(slots=True)
class _Listener:
    event_type: type[OperationEvent]
    name: str | None
    fn: Callable[[Any], Awaitable[None]]
    limit: asyncio.Semaphore | None         # None = synchronous listener


class EventBus:
    def __init__(self) -> None:
        self._listeners: list[_Listener] = []
        self._tasks: set[asyncio.Task[None]] = set()
        self._recorders: list[list[OperationEvent]] = []

    def listener(
        self, event_type: type[E], *, name: str | None = None, background: bool = False, concurrency: int = 10
    ) -> Callable[[Handler[E]], Handler[E]]:
        def register(fn: Handler[E]) -> Handler[E]:
            limit = asyncio.Semaphore(concurrency) if background else None
            self._listeners.append(_Listener(event_type, name, fn, limit))
            return fn
        return register

    async def publish(self, event: OperationEvent) -> None:
        for recorder in self._recorders:
            recorder.append(event)
        for lst in self._listeners:
            if not isinstance(event, lst.event_type) or (lst.name and lst.name != event.name):
                continue
            if lst.limit is None:
                await self._invoke(lst, event)
            else:                                            # create_task copies the context (PY-CTX-04)
                task = asyncio.create_task(self._invoke_limited(lst, lst.limit, event))
                self._tasks.add(task)
                BACKLOG.inc()
                task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        BACKLOG.dec()

    async def _invoke_limited(self, lst: _Listener, limit: asyncio.Semaphore, event: OperationEvent) -> None:
        async with limit:                                    # PY-EVT-13
            await self._invoke(lst, event)

    async def _invoke(self, lst: _Listener, event: OperationEvent) -> None:
        try:
            await lst.fn(event)
        except Exception:                                    # PY-EVTI-02
            log.exception("event_listener_failed", listener=lst.fn.__qualname__, eventName=event.name)

    async def drain(self, timeout_s: float = 10.0) -> None:
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=timeout_s)

    @contextmanager
    def recording(self) -> Iterator[list[OperationEvent]]:
        """Tests: collect every published event inside the block."""
        events: list[OperationEvent] = []
        self._recorders.append(events)
        try:
            yield events
        finally:
            self._recorders.remove(events)


bus = EventBus()


@dataclass(slots=True)
class _Scope:
    context: OperationContext
    failed_attempts: int = 0


_current: ContextVar[_Scope | None] = ContextVar("operation", default=None)


@functools.cache
def _event_keys(fn: Callable[..., object]) -> tuple[tuple[str, EventKey], ...]:
    hints = get_type_hints(fn, include_extras=True)
    return tuple((param, meta) for param, hint in hints.items()
                 for meta in get_args(hint)[1:] if isinstance(meta, EventKey))


def publish_outcome(prefix: str, *, include_result: bool = True
                    ) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    def decorate(fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        signature = inspect.signature(fn)
        PUBLISHED_OPERATIONS.append(f"{fn.__module__}.{fn.__qualname__}")

        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            bound = signature.bind(*args, **kwargs)
            keys = {meta.name: bound.arguments.get(param) for param, meta in _event_keys(fn)}
            logged = frozenset(meta.name for _, meta in _event_keys(fn) if meta.log)
            scope = _Scope(OperationContext(prefix, MappingProxyType(keys), logged, current_context()))
            token, start = _current.set(scope), time.perf_counter()
            try:
                with structlog.contextvars.bound_contextvars(operation=prefix):   # PY-OBS-03
                    try:
                        result = await fn(*args, **kwargs)
                    except Exception as exc:
                        await bus.publish(OperationFailed(scope.context, exc, is_retryable(exc),
                                                          time.perf_counter() - start))
                        raise
                    await bus.publish(OperationSucceeded(scope.context, result if include_result else None,
                                                         time.perf_counter() - start))
                    return result
            finally:
                _current.reset(token)
        return wrapper
    return decorate


async def report_attempt_failure(error: BaseException) -> None:
    """Called by retryable_step for every failed attempt (PY-EVTI-04)."""
    if (scope := _current.get()) is not None:
        scope.failed_attempts += 1
        await bus.publish(OperationAttemptFailed(scope.context, scope.failed_attempts, error))
