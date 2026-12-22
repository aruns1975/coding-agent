---
id: python/configuration
title: Configuration
code: CFG
load_when: adding/changing settings, environment variables, or secrets
related: [python/security, python/fastapi-api]
---

# Configuration

Twelve-factor: every environment-specific value comes from an environment variable. Settings are
loaded once into a typed, validated `pydantic-settings` model and injected wherever needed.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-CFG-01 | MUST | Read all configuration through one `Settings(BaseSettings)` class in `core/settings.py`. |
| PY-CFG-02 | MUST NOT | Call `os.environ`/`os.getenv` outside `core/settings.py`. |
| PY-CFG-03 | MUST | Secrets are `SecretStr` fields with **no default**, so startup fails if one is missing. Call `.get_secret_value()` only where the secret is used. |
| PY-CFG-04 | MUST | Expose settings through a cached `get_settings()` and inject it with `Depends(get_settings)` in routes. Tests override it via `app.dependency_overrides`. |
| PY-CFG-05 | MUST | Use typed fields: `int`, `float` seconds for timeouts, `HttpUrl`/`AnyUrl` for URLs, `StrEnum`/`Literal` for modes. Never parse strings by hand. |
| PY-CFG-06 | SHOULD | Group related settings into nested models and set `env_nested_delimiter="__"` (`DB__POOL_SIZE` → `db.pool_size`). |
| PY-CFG-07 | MUST | Local values live in the committed `.env` and the git-ignored `.env_secret` (C-LOCAL-02/03). `Settings` reads both (`env_file=(".env", ".env_secret")`); real environment variables win. Commit `.env_secret.example`, never `.env_secret`. |
| PY-CFG-08 | MUST | Fields whose value differs between environments have **no default**; the value comes from `.env` locally and Helm when deployed. Constants may have defaults. |
| PY-CFG-09 | MUST | PY-CFG-02 is enforced by ruff's banned-API rule (`TID251` on `os.getenv`/`os.environ`, `packaging-tooling.md`), so a violation fails CI. Never add a per-file ignore for it. |
| PY-CFG-10 | MUST | The environment name comes from the org-wide `FK_ENV` variable (set by Helm), not from a service-specific variable. |

## Template — `core/settings.py`

```python
"""Application settings loaded from the environment."""

from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseModel):
    url: SecretStr                                   # e.g. postgresql+asyncpg://user:pass@host/db
    pool_size: int = Field(default=10, ge=1, le=100)
    echo: bool = False


class {{Downstream}}Settings(BaseModel):
    base_url: HttpUrl                                # per environment: no default (PY-CFG-08)
    timeout_seconds: float = Field(default=5.0, gt=0)


class AuthSettings(BaseModel):                       # authentication.md (PY-AUTH-03)
    issuer: HttpUrl
    audience: str
    jwks_url: HttpUrl
    tenant_claim: str = "tenant_id"
    roles_claim: str = "roles"
    client_id_claim: str = "azp"
    service_scope: str = "internal-service"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env_secret"),  # local values (PY-CFG-07); real env vars take precedence
        env_nested_delimiter="__",
        extra="ignore",
    )

    service_name: str = "{{service-name}}"
    version: str = "0.1.0"
    environment: Literal["local", "dev", "qat", "stg", "prod"] = Field(default="local", validation_alias="FK_ENV")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    db: DatabaseSettings
    auth: AuthSettings
    {{downstream}}: {{Downstream}}Settings


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # required fields come from env
```

## Template — `.env` / `.env_secret.example`

Use `env-python` and `env_secret.example` from `.claude/references/common/templates/local/`
(`common/local-development.md`).

## Examples

### PY-CFG-02/04 — Injected settings

```python
# ❌
TIMEOUT = float(os.getenv("CARRIER_TIMEOUT", "5"))
```

```python
# ✅
SettingsDep = Annotated[Settings, Depends(get_settings)]

def get_carrier_client(settings: SettingsDep, http: HttpClientDep) -> CarrierClient:
    return CarrierClient(http, settings.carrier)
```

### Test override

```python
app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **TEST_SETTINGS)   # never reads .env (C-LOCAL-10)
```

## Review checklist

- [ ] PY-CFG-02/09 No `os.getenv`/`os.environ`. Ruff `TID251` is enabled with no ignores.
- [ ] PY-CFG-03 Secrets are `SecretStr` without defaults.
- [ ] PY-CFG-05 Timeouts and URLs are typed.
- [ ] PY-CFG-07/08 New fields have values in `.env`/`.env_secret(.example)` and Helm (C-LOCAL-04). `.env_secret` isn't committed.
