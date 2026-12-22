---
id: python/packaging-tooling
title: Packaging & Tooling (pyproject, uv, ruff, mypy, pytest)
code: TOOL
load_when: creating/editing pyproject.toml, adding dependencies, configuring lint/type/test tools
related: [python/project-structure, python/testing, python/code-style]
---

# Packaging & Tooling

One `pyproject.toml` configures everything. `uv` manages Python, the virtualenv and a committed
lockfile. `ruff` handles format and lint, `mypy` handles types, and `pytest` handles tests.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-TOOL-01 | MUST | Use `pyproject.toml` only. No `setup.py`, `setup.cfg`, `requirements*.txt` (export them only if a deploy target needs it). |
| PY-TOOL-02 | MUST | Manage deps with `uv` (`uv add`, `uv add --dev`, `uv sync`) and commit `uv.lock`. |
| PY-TOOL-03 | MUST | Pin the Python version in `requires-python` and `.python-version` (`3.13`, the runtime image's version, PY-IMG-15). |
| PY-TOOL-04 | MUST | Runtime deps go in `[project].dependencies` with lower bounds (`>=x.y`). Dev tools go in `[dependency-groups].dev`. |
| PY-TOOL-05 | MUST | CI runs, in order: `uv sync --locked`, `ruff format --check`, `ruff check`, `mypy`, `pytest`. Any failure blocks merge. |
| PY-TOOL-06 | MUST | Coverage gate ≥ 85% (`--cov-fail-under=85`). |
| PY-TOOL-07 | MUST NOT | Add a dependency that duplicates an existing one's purpose (e.g. `requests` alongside `httpx`). |
| PY-TOOL-08 | SHOULD | Run the same checks locally with pre-commit, or `uv run` scripts. |

## Template — pyproject.toml

```toml
[project]
name = "{{service-name}}"
version = "0.1.0"
description = "{{One-line description}}"
requires-python = ">=3.13"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "pydantic>=2.8",
    "pydantic-settings>=2.4",
    "httpx>=0.27",
    "structlog>=24.1",
    "sqlalchemy[asyncio]>=2.0",
    "asyncpg>=0.29",
    "alembic>=1.13",
    "tenacity>=9.0",
    "prometheus-client>=0.20",
    "pyjwt[crypto]>=2.8",
]

[dependency-groups]
dev = [
    "ruff>=0.6",
    "mypy>=1.11",
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "pytest-cov>=5.0",
    "testcontainers[postgres]>=4.8",
    "respx>=0.21",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/{{package}}"]

# ---------- ruff ----------
[tool.ruff]
line-length = 110
target-version = "py313"
src = ["src", "tests"]

[tool.ruff.lint]
select = [
    "E", "W", "F",   # pycodestyle, pyflakes
    "I",             # isort
    "N",             # pep8-naming
    "UP",            # pyupgrade (modern syntax)
    "B",             # bugbear
    "A",             # builtins shadowing
    "C4",            # comprehensions
    "SIM",           # simplify
    "RET",           # return
    "PTH",           # pathlib
    "DTZ",           # naive datetimes
    "T20",           # print
    "S",             # bandit security
    "ASYNC",         # async pitfalls
    "TID",           # banned APIs below
    "RUF",
]
ignore = []

[tool.ruff.lint.flake8-tidy-imports.banned-api]
"os.getenv".msg = "PY-CFG-02: read configuration through Settings"
"os.environ".msg = "PY-CFG-02: read configuration through Settings"
"jwt.decode".msg = "PY-AUTH-01: only core/auth.py verifies tokens"
"tenacity.retry".msg = "PY-RETRY-01: use common.retry.retryable_step"

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]   # assert allowed in tests
"src/{{package}}/core/auth.py" = ["TID251"]   # the one place that decodes JWTs

# ---------- mypy ----------
[tool.mypy]
python_version = "3.13"
strict = true
plugins = ["pydantic.mypy"]
mypy_path = "src"

# ---------- pytest ----------
[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "-ra --strict-markers --cov={{package}} --cov-report=term-missing --cov-fail-under=85"
markers = ["integration: needs Docker / external services"]
```

## Common commands

| Goal | Command |
|---|---|
| Install everything | `uv sync` |
| Add runtime / dev dep | `uv add httpx` / `uv add --dev pytest-mock` |
| Format + lint fix | `uv run ruff format && uv run ruff check --fix` |
| Type check | `uv run mypy src tests` |
| Unit tests only | `uv run pytest -m "not integration"` |
| Run the app | `uv run uvicorn {{package}}.main:app --reload` |

## Review checklist

- [ ] PY-TOOL-01 No `setup.py` or `requirements.txt` added.
- [ ] PY-TOOL-02 `uv.lock` updated in the same commit as dependency changes.
- [ ] PY-TOOL-04 Dev tools are not runtime deps.
- [ ] PY-TOOL-05 All five CI steps pass locally.
- [ ] PY-TOOL-07 No duplicate-purpose libraries.
