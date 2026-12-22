---
id: python/code-style
title: Code Style & Naming
code: STYLE
load_when: writing or reviewing any Python code
related: [python/packaging-tooling, python/type-safety]
---

# Code Style & Naming

`ruff format` and `ruff check` decide formatting and lint (config in `packaging-tooling.md`).
This doc covers what tooling can't: naming, module shape, docstrings and dependency wiring.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-STYLE-01 | MUST | Code passes `ruff format --check` and `ruff check` with the project config. No per-line `noqa` without a reason comment. |
| PY-STYLE-02 | MUST | Modules/functions/variables `snake_case`, classes `PascalCase`, constants `UPPER_SNAKE_CASE`, private names `_leading_underscore`. |
| PY-STYLE-03 | MUST | Name by role: `*_router.py`/`router`, `*Service`, `*Repository`, `*Client`, `*Settings`, schemas `*Request`/`*Response`. |
| PY-STYLE-04 | MUST | Use absolute imports from the package root (`from {{package}}.shipment.service import …`). No relative `..` imports across features. |
| PY-STYLE-05 | MUST NOT | Use wildcard imports or module-level side effects (network/DB calls at import time). |
| PY-STYLE-06 | MUST | Inject dependencies through `__init__` (classes) or FastAPI `Depends` (routes). Don't instantiate collaborators inside methods. |
| PY-STYLE-07 | MUST | Public modules, classes and functions have a one-line docstring (Google style when params need explaining). |
| PY-STYLE-08 | SHOULD | Keep functions ≤ 30 lines and modules ≤ 400 lines. Split when exceeded. |
| PY-STYLE-09 | SHOULD | Return early and avoid nesting deeper than 3 levels. |
| PY-STYLE-10 | MUST NOT | Use `print` in application code. Use the logger. |
| PY-STYLE-11 | MUST NOT | Use bare `except:` or `except Exception: pass` (see `error-handling.md`). |
| PY-STYLE-12 | SHOULD | Prefer pure functions and immutable data. Keep I/O at the edges (routers, repositories, clients). |

## Examples

### PY-STYLE-06 — Constructor injection

```python
# ❌ hidden dependency, untestable
class ShipmentService:
    def get(self, shipment_id: str) -> Shipment:
        repo = ShipmentRepository(create_session())
        return repo.get(shipment_id)
```

```python
# ✅
class ShipmentService:
    """Use cases for shipments."""

    def __init__(self, repository: ShipmentRepository, clock: Clock) -> None:
        self._repository = repository
        self._clock = clock

    async def get(self, shipment_id: str) -> Shipment:
        shipment = await self._repository.get(shipment_id)
        if shipment is None:
            raise AppError.not_found("shipment", shipment_id)
        return shipment
```

### PY-STYLE-09 — Early return

```python
# ❌
def can_dispatch(s: Shipment) -> bool:
    if s.status == Status.NEW:
        if s.carrier_id:
            if s.pickup_at > now():
                return True
    return False
```

```python
# ✅
def can_dispatch(s: Shipment, now: datetime) -> bool:
    if s.status is not Status.NEW or not s.carrier_id:
        return False
    return s.pickup_at > now
```

## Template — service module

```python
"""{{Feature}} use cases."""

import uuid

from {{package}}.common.errors import AppError
from {{package}}.{{feature}}.models import {{Entity}}
from {{package}}.{{feature}}.repository import {{Entity}}Repository


class {{Feature}}Service:
    """{{One-line purpose.}}"""

    def __init__(self, repository: {{Entity}}Repository) -> None:
        self._repository = repository

    async def get(self, entity_id: uuid.UUID) -> {{Entity}}:
        """Return the {{entity}} or raise AppError(NOT_FOUND)."""
        entity = await self._repository.get(entity_id)
        if entity is None:
            raise AppError.not_found("{{entity}}", entity_id)
        return entity
```

## Review checklist

- [ ] PY-STYLE-01 `ruff format --check && ruff check` pass.
- [ ] PY-STYLE-04 No cross-feature relative imports.
- [ ] PY-STYLE-05 Importing a module does no I/O.
- [ ] PY-STYLE-06 Collaborators are injected.
- [ ] PY-STYLE-10 No `print`.
