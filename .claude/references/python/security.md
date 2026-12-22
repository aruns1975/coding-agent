---
id: python/security
title: Security Basics
code: SEC
load_when: handling auth, user input, secrets, files/URLs/subprocesses, deserialisation, or adding dependencies
related: [python/configuration, python/fastapi-api, python/observability]
---

# Security Basics

Baseline secure-coding rules for every Python service. Auth is stateless JWT bearer tokens,
validated against the issuer's JWKS. Secrets come only from the environment or a secret manager.

## Rules

| ID | Level | Rule |
|---|---|---|
| PY-SEC-01 | MUST | Secrets come from env vars or a secret manager as `SecretStr` (PY-CFG-03). Never commit them, never default them. |
| PY-SEC-02 | MUST | Authenticate every `/api` route through a shared dependency that verifies the JWT signature, `exp`, `iss`, `aud` and an allow-listed `alg`. |
| PY-SEC-03 | MUST | Authorise in the service for domain rules (ownership, roles). Route-level auth alone is not enough. |
| PY-SEC-04 | MUST | Enforce tenant isolation: every query on tenant data filters by the tenant from the **verified** token. |
| PY-SEC-05 | MUST | Validate all input with Pydantic constraints (PY-API-06). Cap string, list and upload sizes. |
| PY-SEC-06 | MUST NOT | Build SQL, shell commands, file paths or URLs from user input by string concatenation. Use bound params, `subprocess.run([...])` without `shell=True`, and resolved-path checks. |
| PY-SEC-07 | MUST NOT | Deserialise untrusted data with `pickle`, `marshal`, `yaml.load` (use `yaml.safe_load`), or `eval`/`exec`. |
| PY-SEC-08 | MUST | Protect user-influenced outbound URLs against SSRF: allow-list hosts and reject private/loopback/link-local IPs. |
| PY-SEC-09 | MUST NOT | Log or return secrets, tokens or PII (PY-OBS-06). Error details stay generic (PY-ERR-07). |
| PY-SEC-10 | MUST | Keep ruff `S` (bandit) rules enabled. Suppressions need a justification comment. |
| PY-SEC-11 | MUST | Scan dependencies in CI (`uvx pip-audit` or the org scanner). Fix critical/high findings before release. |
| PY-SEC-12 | SHOULD | Use `secrets.token_urlsafe` for tokens and `hmac.compare_digest` for secret comparisons. |

## Template — JWT auth dependency (PyJWT)

```python
# core/auth.py
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from {{package}}.core.settings import get_settings

_bearer = HTTPBearer(auto_error=False)
_settings = get_settings()
_jwks = jwt.PyJWKClient(str(_settings.auth.jwks_url), cache_keys=True)


@dataclass(frozen=True, slots=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str]


def get_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"})
    try:
        key = _jwks.get_signing_key_from_jwt(creds.credentials).key
        claims = jwt.decode(
            creds.credentials,
            key,
            algorithms=["RS256"],                  # PY-SEC-02: allow-list
            audience=_settings.auth.audience,
            issuer=str(_settings.auth.issuer),
        )
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Bearer"}) from None
    return Principal(claims["sub"], claims["tenant_id"], frozenset(claims.get("roles", [])))


PrincipalDep = Annotated[Principal, Depends(get_principal)]
```

Apply it to all API routes: `app.include_router(router, prefix="/api/v1", dependencies=[Depends(get_principal)])`.

## Examples

### PY-SEC-04 — Tenant isolation

```python
# ❌
return await repo.get(shipment_id)
```

```python
# ✅
return await repo.get_for_tenant(shipment_id, tenant_id=principal.tenant_id)
```

### PY-SEC-06 — Paths and subprocesses

```python
# ❌
path = BASE_DIR / user_filename
subprocess.run(f"convert {path} out.pdf", shell=True)
```

```python
# ✅
path = (BASE_DIR / user_filename).resolve()
if not path.is_relative_to(BASE_DIR):
    raise ValidationFailedError("Invalid file name")
subprocess.run(["convert", str(path), "out.pdf"], check=True, timeout=30)
```

## Review checklist

- [ ] PY-SEC-01 No secrets in code, defaults or fixtures.
- [ ] PY-SEC-02/03 New routes are authenticated and authorised.
- [ ] PY-SEC-04 Tenant-scoped queries filter by the verified tenant.
- [ ] PY-SEC-06/07 No string-built SQL, shell or paths. No unsafe deserialisation.
- [ ] PY-SEC-10/11 Bandit rules and the dependency audit are clean.
