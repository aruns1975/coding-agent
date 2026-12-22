---
id: python/persistence
title: Persistence — SQLAlchemy 2 (async)
code: DB
load_when: adding ORM models, repositories, queries or transactions (schema changes: common/database-schema.md)
related: [python/type-safety, python/testing]
---

# Persistence — SQLAlchemy 2 (async)

PostgreSQL via SQLAlchemy 2.x with the asyncio extension (`asyncpg`). Models use typed `Mapped[]`
declarations, Liquibase SQL in `packaging/sql` owns the schema (`common/database-schema.md`), and
repositories own all queries. Services own the
transaction boundary.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-DB-01 | MUST | Use SQLAlchemy 2.x style only: `DeclarativeBase`, `Mapped[...]`, `mapped_column`, `select()`. No legacy `Query` API. |
| PY-DB-02 | MUST | Create one `AsyncEngine` per process (`pool_pre_ping=True`) and an `async_sessionmaker(expire_on_commit=False)`. One `AsyncSession` per request via a dependency. |
| PY-DB-03 | MUST | Services commit explicitly (`await repository.commit()`) at the end of a write use case. The session dependency only rolls back and closes. |
| PY-DB-04 | MUST | Queries live in `*Repository` classes. Services and routers don't build SQL. |
| PY-DB-05 | MUST | Set relationships to `lazy="raise"` and load them explicitly with `selectinload`/`joinedload`. Implicit lazy loads fail under asyncio and hide N+1s. |
| PY-DB-06 | MUST | The schema is managed only by Liquibase SQL in `packaging/sql` (C-SQL-01). No Alembic, no `metadata.create_all`. Every model change ships with its SQL change in the same commit (C-SQL-13). Never edit a released changeset (C-SQL-05). |
| PY-DB-07 | MUST | Use `DateTime(timezone=True)` and UTC for timestamps. Map PostgreSQL enum types from `01_types` with `Enum(MyEnum, name="<type>", create_type=False)` (the type is created by SQL, not the ORM). |
| PY-DB-08 | MUST | Paginate list queries (`limit`/`offset` or keyset). Never `select(Model)` without bounds on a growing table. |
| PY-DB-09 | MUST NOT | Interpolate values into SQL strings. Use bound parameters (`text("… :id")`, `.where(Model.id == id)`). |
| PY-DB-10 | SHOULD | Add optimistic locking (`version_id_col`) on aggregates that are updated concurrently. |
| PY-DB-11 | MUST | Index foreign keys and hot `WHERE`/`ORDER BY` columns in `04_indexes`, in the same commit that introduces them (C-SQL-08). |
| PY-DB-12 | MUST | Writes that must survive transient DB failures run in a retryable step that opens its own transaction (`async with sessions.begin()`), not in the request session (PY-RETRY-03/04). |
| PY-DB-13 | MUST | Every query on tenant-owned tables filters by `require_tenant_id()` (PY-SEC-04). |

## Template — `core/db.py`

```python
"""Database engine and session dependency."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from {{package}}.core.settings import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_async_engine(
    _settings.db.url.get_secret_value(),
    pool_size=_settings.db.pool_size,
    pool_pre_ping=True,
    echo=_settings.db.echo,
)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:   # rolls back uncommitted work and closes on exit
        yield session


async def dispose_engine() -> None:
    await engine.dispose()


SessionDep = Annotated[AsyncSession, Depends(get_session)]
```

## Template — model + repository

```python
# {{feature}}/models.py
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship


class {{Entity}}(Base):
    __tablename__ = "{{table}}"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[{{Entity}}Status] = mapped_column(Enum({{Entity}}Status, native_enum=False, length=32), index=True)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    stops: Mapped[list["Stop"]] = relationship(back_populates="{{entity}}", lazy="raise")

    __mapper_args__ = {"version_id_col": version}
```

```python
# {{feature}}/repository.py
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class {{Entity}}Repository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, entity_id: uuid.UUID) -> {{Entity}} | None:
        return await self._session.get({{Entity}}, entity_id)

    async def get_with_stops(self, entity_id: uuid.UUID) -> {{Entity}} | None:
        stmt = select({{Entity}}).where({{Entity}}.id == entity_id).options(selectinload({{Entity}}.stops))
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def page(self, *, page: int, size: int) -> tuple[list[{{Entity}}], int]:
        rows = await self._session.scalars(
            select({{Entity}}).order_by({{Entity}}.created_at.desc()).limit(size).offset(page * size)
        )
        total = await self._session.scalar(select(func.count()).select_from({{Entity}}))
        return list(rows), total or 0

    def add(self, entity: {{Entity}}) -> None:
        self._session.add(entity)

    async def commit(self) -> None:
        await self._session.commit()
```

```python
# {{feature}}/service.py — explicit commit (PY-DB-03)
async def create(self, reference: str) -> {{Entity}}:
    entity = {{Entity}}(reference=reference, status={{Entity}}Status.NEW)
    self._repository.add(entity)
    try:
        await self._repository.commit()
    except IntegrityError as exc:
        raise AppError(ErrorType.CONFLICT, "{{entity}} reference already exists") from exc
    return entity
```

## Review checklist

- [ ] PY-DB-01 No legacy `session.query(...)`.
- [ ] PY-DB-03 Write use cases commit explicitly. Errors are translated.
- [ ] PY-DB-05 Relationships use `lazy="raise"`. Loads are explicit.
- [ ] PY-DB-06 Model changes come with `packaging/sql` changes. Released changesets are untouched.
- [ ] PY-DB-08 List queries are bounded.
- [ ] PY-DB-11 New FK and filter columns are indexed.
