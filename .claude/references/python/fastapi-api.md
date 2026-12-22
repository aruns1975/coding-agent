---
id: python/fastapi-api
title: FastAPI REST API Design
code: API
load_when: adding or changing HTTP endpoints, request/response schemas, or dependencies
related: [python/request-context-headers, python/authentication, python/error-handling, python/project-structure, python/testing]
---

# FastAPI REST API Design

Resource-oriented JSON. Contracts are Pydantic models, dependencies are declared with
`Annotated[..., Depends(...)]`, startup and shutdown run in `lifespan`, and errors are
`application/problem+json` (see `error-handling.md`).

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-API-01 | MUST | Paths are `/api/v{n}/{resources}` (plural, kebab-case) with no trailing slash or verbs. |
| PY-API-02 | MUST | Request and response bodies are Pydantic models named `{Action}{Resource}Request` / `{Resource}Response`. Set `response_model` (or a return annotation) on every route. |
| PY-API-03 | MUST | Declare dependencies as `Annotated` aliases (`ServiceDep = Annotated[Service, Depends(get_service)]`). |
| PY-API-04 | MUST | Status codes: `200` read/update, `201` create (+ `Location` header), `202` accepted, `204` delete. Set them with `status_code=`. |
| PY-API-05 | MUST | Paginate collections (`page` ≥ 0, `size` 1–100) and return `PageResponse[T]`. |
| PY-API-06 | MUST | Constrain inputs with `Field`/`Query`/`Path` (`min_length`, `max_length`, `ge`, `le`, `pattern`). |
| PY-API-07 | MUST | Use `async def` routes and async I/O throughout. If a library is sync-only, call it via `asyncio.to_thread` (see `async-concurrency.md`). |
| PY-API-08 | MUST | Create shared resources (HTTP client, DB engine) in `lifespan`, not per request and not at import time. |
| PY-API-09 | MUST | Response models set `model_config = ConfigDict(from_attributes=True)` when built from ORM objects. Use `extra="forbid"` on request models. |
| PY-API-10 | SHOULD | Give every route `summary=` and `tags=`. Document error responses with `responses={404: {...}}`. |
| PY-API-11 | MUST NOT | Expose ORM models, internal IDs or stack traces. |
| PY-API-12 | MUST | `/api` routers are mounted with `dependencies=[Depends(require_caller), Depends(context_headers)]`. Routes never declare `Header()` for context headers, or take tenant/user from a body, path or query (`request-context-headers.md`). |

## Template — `schemas.py`

```python
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Create{{Entity}}Request(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reference: str = Field(min_length=1, max_length=64)
    pickup_at: datetime


class {{Entity}}Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference: str
    status: {{Entity}}Status
    created_at: datetime


class PageResponse[T](BaseModel):
    items: list[T]
    page: int
    size: int
    total_items: int
```

## Template — `dependencies.py` + `router.py`

```python
# dependencies.py
from typing import Annotated

from fastapi import Depends

from {{package}}.core.db import SessionDep
from {{package}}.{{feature}}.repository import {{Entity}}Repository
from {{package}}.{{feature}}.service import {{Feature}}Service


def get_{{feature}}_service(session: SessionDep) -> {{Feature}}Service:
    return {{Feature}}Service({{Entity}}Repository(session))


{{Feature}}ServiceDep = Annotated[{{Feature}}Service, Depends(get_{{feature}}_service)]
```

```python
# router.py
from typing import Annotated

import uuid

from fastapi import APIRouter, Query, Response, status

router = APIRouter(prefix="/{{resources}}", tags=["{{Resources}}"])


@router.get("/{entity_id}", summary="Get a {{resource}}", responses={404: {"description": "Not found"}})
async def get_{{resource}}(
    entity_id: uuid.UUID,
    service: {{Feature}}ServiceDep,
) -> {{Entity}}Response:
    return {{Entity}}Response.model_validate(await service.get(entity_id))


@router.get("", summary="List {{resources}}")
async def list_{{resources}}(
    service: {{Feature}}ServiceDep,
    page: Annotated[int, Query(ge=0)] = 0,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PageResponse[{{Entity}}Response]:
    items, total = await service.list(page=page, size=size)
    return PageResponse(
        items=[{{Entity}}Response.model_validate(i) for i in items], page=page, size=size, total_items=total
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a {{resource}}")
async def create_{{resource}}(
    body: Create{{Entity}}Request, service: {{Feature}}ServiceDep, response: Response
) -> {{Entity}}Response:
    created = await service.create(body.reference, body.pickup_at)
    response.headers["Location"] = f"/api/v1/{{resources}}/{created.id}"
    return {{Entity}}Response.model_validate(created)


@router.delete("/{entity_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a {{resource}}")
async def delete_{{resource}}(entity_id: uuid.UUID, service: {{Feature}}ServiceDep) -> None:
    await service.delete(entity_id)
```

## Examples

### PY-API-03 — Annotated dependencies

```python
# ❌ repeated, untyped default-arg style
async def get(id: str, service: ShipmentService = Depends(get_service)): ...
```

```python
# ✅
async def get(id: str, service: ShipmentServiceDep) -> ShipmentResponse: ...
```

### PY-API-07 — Never block the event loop

```python
# ❌ sync HTTP inside async route blocks every request
resp = requests.get(url, timeout=5)
```

```python
# ✅
resp = await http_client.get(url)
```

## Review checklist

- [ ] PY-API-01 Paths are versioned, plural and kebab-case.
- [ ] PY-API-02 Every route has a typed response model.
- [ ] PY-API-04 Create returns 201 + `Location`. Delete returns 204.
- [ ] PY-API-05 Collections are paginated with a max size.
- [ ] PY-API-07 No blocking calls in `async def`.
- [ ] PY-API-09 Request models forbid extra fields.
