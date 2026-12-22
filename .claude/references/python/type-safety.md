---
id: python/type-safety
title: Type Safety
code: TYPE
load_when: writing or reviewing any Python code; adding interfaces/protocols; fixing mypy errors
related: [python/language-features, python/packaging-tooling]
---

# Type Safety

All code is fully annotated and checked with `mypy --strict`. Types are the contract between
modules: use `Protocol` for seams, Pydantic at IO boundaries, and keep `Any` out.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-TYPE-01 | MUST | Annotate every function signature, including `-> None`, and every class attribute. |
| PY-TYPE-02 | MUST | `mypy --strict` passes in CI. New code introduces no `# type: ignore` without an error code and a reason (`# type: ignore[arg-type]  # lib stub wrong`). |
| PY-TYPE-03 | MUST NOT | Use `Any` in public signatures. Use `object` for "anything", `JsonValue` aliases for JSON, or generics. |
| PY-TYPE-04 | MUST | Define dependency seams as `typing.Protocol` (structural), not ABCs, unless shared implementation is needed. |
| PY-TYPE-05 | MUST | Parse untyped input (HTTP, Kafka, files, env) into Pydantic models at the boundary. Inner code receives typed objects only. |
| PY-TYPE-06 | SHOULD | Use `Literal[...]`/`StrEnum` for closed string sets, `NewType` for IDs that must not be mixed (`ShipmentId` vs `CarrierId`). |
| PY-TYPE-07 | SHOULD | Use `Final` for module constants and `ClassVar` for class-level constants. |
| PY-TYPE-08 | SHOULD | Use `TypedDict` only for dict-shaped third-party payloads you can't convert. Otherwise use dataclass/Pydantic. |
| PY-TYPE-09 | MUST | Use `collections.abc` types for parameters (`Sequence`, `Mapping`, `Iterable`, `Callable`) and concrete types for returns. |
| PY-TYPE-10 | MUST NOT | Use `cast()` to silence errors without a comment explaining why it's safe. |

## Examples

### PY-TYPE-03/05 — Boundary parsing instead of Any

```python
# ❌
def handle(payload: dict[str, Any]) -> None:
    carrier = payload["carrier"]["id"]     # KeyError / wrong type at runtime
```

```python
# ✅
class CarrierRef(BaseModel):
    id: str

class StatusEvent(BaseModel):
    shipment_id: str
    carrier: CarrierRef
    status: Status

def handle(raw: bytes) -> None:
    event = StatusEvent.model_validate_json(raw)
    process(event)          # fully typed from here on
```

### PY-TYPE-04 — Protocol seam

```python
from typing import Protocol


class CarrierGateway(Protocol):
    async def quote(self, lane_id: str) -> Quote: ...


class QuoteService:
    def __init__(self, gateway: CarrierGateway) -> None:   # any object with .quote works, incl. fakes
        self._gateway = gateway
```

### PY-TYPE-06 — NewType IDs

```python
from typing import NewType

ShipmentId = NewType("ShipmentId", str)
CarrierId = NewType("CarrierId", str)

def assign(shipment_id: ShipmentId, carrier_id: CarrierId) -> None: ...

assign(CarrierId("c1"), ShipmentId("s1"))   # mypy error: arguments swapped
```

### PY-TYPE-09 — Accept abstract, return concrete

```python
from collections.abc import Iterable

def total_weight(items: Iterable[Item]) -> Decimal: ...
def active(shipments: Sequence[Shipment]) -> list[Shipment]: ...
```

## Template — protocol + fake for tests

```python
# app/{{feature}}/ports.py
class {{Port}}(Protocol):
    async def {{method}}(self, {{arg}}: {{ArgType}}) -> {{Result}}: ...


# tests/fakes.py
class Fake{{Port}}:
    def __init__(self, result: {{Result}}) -> None:
        self.calls: list[{{ArgType}}] = []
        self._result = result

    async def {{method}}(self, {{arg}}: {{ArgType}}) -> {{Result}}:
        self.calls.append({{arg}})
        return self._result
```

## Review checklist

- [ ] PY-TYPE-01 All signatures annotated.
- [ ] PY-TYPE-02 `mypy --strict` clean. Every ignore has a code and a reason.
- [ ] PY-TYPE-03 No `Any` in public signatures.
- [ ] PY-TYPE-05 External input is parsed with Pydantic at the edge.
- [ ] PY-TYPE-10 `cast()` uses are justified.
