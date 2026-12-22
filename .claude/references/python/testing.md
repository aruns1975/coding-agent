---
id: python/testing
title: Testing
code: TEST
load_when: writing, fixing or reviewing tests
related: [python/packaging-tooling, python/persistence, python/fastapi-api]
---

# Testing

Test-first with `pytest`. Most tests are fast unit tests with fakes. API tests drive the ASGI app
in-process with `httpx`, and a small set of integration tests use real Postgres via Testcontainers.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-TEST-01 | MUST | Use `pytest` with plain `assert`, fixtures and `pytest-asyncio` (`asyncio_mode = "auto"`). No `unittest.TestCase`. |
| PY-TEST-02 | MUST | Name files `test_*.py` and functions `test_<unit>_<behaviour>`. Put unit tests in `tests/unit/` and integration tests in `tests/integration/` marked `@pytest.mark.integration`. |
| PY-TEST-03 | MUST | Unit test services with hand-written fakes of their `Protocol` dependencies (see `type-safety.md`). Use `unittest.mock` only for third-party edges. |
| PY-TEST-04 | MUST | API tests use `httpx.AsyncClient(transport=ASGITransport(app=app))`, replace dependencies with `app.dependency_overrides`, and authenticate through `create_app(verifier=FakeVerifier(...))` (PY-AUTH-11). Outbound HTTP is mocked with `respx`. |
| PY-TEST-05 | MUST | DB tests run against real Postgres (Testcontainers). No SQLite stand-in for Postgres behaviour. |
| PY-TEST-06 | MUST | Structure tests as Arrange / Act / Assert, one behaviour per test. Use `@pytest.mark.parametrize` for input variations. |
| PY-TEST-07 | MUST | Build test data with factory functions/fixtures (`make_shipment(**overrides)`), not copy-pasted literals. |
| PY-TEST-08 | MUST | Control time by injecting a clock or passing `now`. No real `datetime.now()` in code under test. |
| PY-TEST-09 | MUST | Coverage ≥ 85% (PY-TOOL-06), and every `AppError` path has a test. |
| PY-TEST-10 | MUST NOT | Use `time.sleep`/`asyncio.sleep` to wait for async effects. Await the operation or poll with a timeout. |
| PY-TEST-11 | MUST NOT | Let tests depend on order or shared mutable state. Each test sets up its own data. |

## Template — `tests/conftest.py`

```python
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from fastapi import FastAPI

from {{package}}.main import create_app


@pytest.fixture
def app() -> Iterator[FastAPI]:
    app = create_app()
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)   # note: does not run lifespan; override deps that need it
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
```

## Template — service unit test with a fake

```python
import uuid

import pytest

from {{package}}.common.errors import AppError, ErrorType
from {{package}}.{{feature}}.service import {{Feature}}Service
from tests.factories import make_{{entity}}
from tests.fakes import InMemory{{Entity}}Repository


async def test_get_returns_existing_{{entity}}() -> None:
    # Arrange
    entity = make_{{entity}}()
    service = {{Feature}}Service(InMemory{{Entity}}Repository([entity]))

    # Act
    result = await service.get(entity.id)

    # Assert
    assert result.id == entity.id


async def test_get_raises_not_found_when_missing() -> None:
    service = {{Feature}}Service(InMemory{{Entity}}Repository([]))

    with pytest.raises(AppError) as exc_info:
        await service.get(uuid.uuid4())
    assert exc_info.value.type is ErrorType.NOT_FOUND
```

## Template — API test

```python
from {{package}}.{{feature}}.dependencies import get_{{feature}}_service


async def test_create_returns_201_with_location(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.dependency_overrides[get_{{feature}}_service] = lambda: {{Feature}}Service(InMemory{{Entity}}Repository([]))

    resp = await client.post("/api/v1/{{resources}}", json={"reference": "REF-1", "pickup_at": "2030-01-01T00:00:00Z"})

    assert resp.status_code == 201
    assert resp.headers["location"].startswith("/api/v1/{{resources}}/")


@pytest.mark.parametrize("body", [{}, {"reference": ""}, {"reference": "x" * 65}])
async def test_create_rejects_invalid_body(client: httpx.AsyncClient, body: dict[str, object]) -> None:
    resp = await client.post("/api/v1/{{resources}}", json=body)

    assert resp.status_code == 422
    assert resp.headers["content-type"] == "application/problem+json"
    assert resp.json()["code"] == "VALIDATION_FAILED"
```

## Template — Postgres integration fixture (schema from `packaging/sql`, C-SQL-14)

```python
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from testcontainers.core.container import DockerContainer
from testcontainers.core.network import Network
from testcontainers.postgres import PostgresContainer

SQL_DIR = Path(__file__).resolve().parents[1] / "packaging" / "sql"
SCHEMA = "{{schema}}"
LIQUIBASE_IMAGE = "liquibase/liquibase:{{liquibase-version}}"
_TRUNCATE_ALL = f"""DO $$ DECLARE t text; BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = '{SCHEMA}' AND tablename NOT LIKE 'databasechangelog%'
  LOOP EXECUTE format('TRUNCATE %I.%I CASCADE', '{SCHEMA}', t); END LOOP; END $$"""


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    with Network() as net, PostgresContainer("postgres:17-alpine", driver="asyncpg") \
            .with_network(net).with_network_aliases("db") as pg:
        jdbc = f"jdbc:postgresql://db:5432/{pg.dbname}"
        liquibase = DockerContainer(LIQUIBASE_IMAGE).with_network(net) \
            .with_volume_mapping(str(SQL_DIR), "/liquibase/changelog", "ro") \
            .with_command(f"--search-path=/liquibase/changelog --changelog-file=changelog-test.yaml --url={jdbc} "
                          f"--username={pg.username} --password={pg.password} update "
                          f"-Dmigration_user={pg.username} -Dapp_user={pg.username}")
        liquibase.start()
        exit_code = liquibase.get_wrapped_container().wait()["StatusCode"]
        logs = liquibase.get_logs()
        liquibase.stop()
        assert exit_code == 0, logs
        yield pg.get_connection_url()


@pytest.fixture
async def session(pg_url: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(pg_url, connect_args={"server_settings": {"search_path": SCHEMA}})
    async with engine.begin() as conn:
        await conn.execute(text(_TRUNCATE_ALL))                   # clean state, schema untouched
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()
```

## Review checklist

- [ ] PY-TEST-03 Services are tested with fakes, not deep mocks.
- [ ] PY-TEST-04 API tests use `ASGITransport` plus dependency overrides.
- [ ] PY-TEST-05 DB behaviour is tested on Postgres.
- [ ] PY-TEST-06 One behaviour per test. Variations are parametrised.
- [ ] PY-TEST-09 Error paths are covered.
- [ ] PY-TEST-10 No sleeps.
