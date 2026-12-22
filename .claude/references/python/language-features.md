---
id: python/language-features
title: Python 3.12+ Language Features
code: LANG
load_when: writing or reviewing any Python code
related: [python/type-safety, python/code-style]
---

# Python 3.12+ Language Features

Write modern Python. Use immutable data classes for data, `match` for structural branching, the
3.12 type-parameter syntax for generics, and `StrEnum` for closed sets of strings.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-LANG-01 | MUST | Model internal data as `@dataclass(frozen=True, slots=True)`, and API/IO schemas as Pydantic models. Don't use raw `dict` for structured data. |
| PY-LANG-02 | MUST | Use PEP 695 syntax for generics (`def first[T](xs: list[T]) -> T`, `class Box[T]:`) and the `type` statement for aliases. |
| PY-LANG-03 | MUST | Use `enum.StrEnum` for string-valued closed sets (statuses, modes). |
| PY-LANG-04 | SHOULD | Use `match` with class/mapping patterns when branching on the shape of data. Add a `case _:` that calls `assert_never` for closed unions. |
| PY-LANG-05 | MUST | Use builtin generics (`list[int]`, `dict[str, X]`) and `X \| None`. Don't use `typing.List`, `Optional`, `Union`. |
| PY-LANG-06 | SHOULD | Use `typing.Self` for fluent/factory returns and `@typing.override` on overriding methods. |
| PY-LANG-07 | MUST | Use f-strings for formatting, except in logging calls (see `observability.md`). |
| PY-LANG-08 | MUST | Use `pathlib.Path` for filesystem paths and `datetime` with `tz=UTC` (never naive datetimes). |
| PY-LANG-09 | SHOULD | Use context managers (`with`/`async with`) for every resource: files, sessions, clients, locks. |
| PY-LANG-10 | MUST NOT | Use mutable default arguments (`def f(x=[])`). Use `None` or `field(default_factory=list)`. |
| PY-LANG-11 | SHOULD | Use `ExceptionGroup`/`except*` when handling `TaskGroup` failures (see `async-concurrency.md`). |

## Examples

### PY-LANG-01 — Frozen dataclass with validation

```python
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if self.amount < 0:
            raise ValueError("amount must be >= 0")
        if len(self.currency) != 3:
            raise ValueError("currency must be ISO-4217")

    def plus(self, other: "Money") -> "Money":
        if other.currency != self.currency:
            raise ValueError("currency mismatch")
        return Money(self.amount + other.amount, self.currency)
```

### PY-LANG-02 — Type parameter syntax

```python
# ❌
from typing import TypeVar, Generic, Optional
T = TypeVar("T")
class Page(Generic[T]): ...
def first(xs: list[T]) -> Optional[T]: ...
```

```python
# ✅
type JsonObject = dict[str, "JsonValue"]
type JsonValue = str | int | float | bool | None | list["JsonValue"] | JsonObject

@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    total: int

def first[T](xs: list[T]) -> T | None:
    return xs[0] if xs else None
```

### PY-LANG-03/04 — StrEnum + match + assert_never

```python
from enum import StrEnum
from typing import assert_never


class Status(StrEnum):
    NEW = "NEW"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"


def label(status: Status) -> str:
    match status:
        case Status.NEW:
            return "Awaiting pickup"
        case Status.IN_TRANSIT:
            return "On the way"
        case Status.DELIVERED:
            return "Delivered"
        case _:
            assert_never(status)   # mypy errors if a new member is not handled
```

### PY-LANG-04 — Structural match on events

```python
match event:
    case {"type": "location", "lat": float(lat), "lon": float(lon)}:
        update_position(lat, lon)
    case {"type": "status", "status": str(s)}:
        update_status(Status(s))
    case _:
        log.warning("unknown_event", keys=list(event))
```

## Template — value object module

```python
"""{{Domain}} value objects."""

from dataclasses import dataclass
from enum import StrEnum


class {{Entity}}Status(StrEnum):
    {{STATE_A}} = "{{STATE_A}}"
    {{STATE_B}} = "{{STATE_B}}"


@dataclass(frozen=True, slots=True)
class {{Entity}}Id:
    value: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError("{{entity}} id must not be empty")
```

## Review checklist

- [ ] PY-LANG-01 No dicts passed around as structured data.
- [ ] PY-LANG-02/05 No `TypeVar`/`Generic`/`Optional`/`List` in new code.
- [ ] PY-LANG-04 Closed unions/enums end in `assert_never`.
- [ ] PY-LANG-08 No naive `datetime.now()`. Use `datetime.now(tz=UTC)`.
- [ ] PY-LANG-10 No mutable defaults.
