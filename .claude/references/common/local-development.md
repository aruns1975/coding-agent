---
id: common/local-development
title: Local Development — Docker Compose infra, .env files, run scripts
code: LOCAL
load_when: scaffolding a service; adding an infrastructure dependency (DB, cache, broker, downstream API); adding or changing an environment variable or secret; running the app locally
related: [common/database-schema, common/helm-deployment, java25/configuration, python/configuration]
---

# Local Development — Docker Compose infra, .env files, run scripts

Every service runs locally with one command against the same infrastructure, schema and variables
it uses in deployed environments. Infra runs in Docker Compose. The app runs on the host
(debuggable, fast restarts) with its environment loaded from `.env` and `.env_secret`.

```
{{service-name}}/
├── .env                      ← committed: every non-secret variable the app reads, local values
├── .env_secret               ← git-ignored: secrets (passwords, tokens, DSNs with credentials)
├── .env_secret.example       ← committed: same keys as .env_secret, placeholder values
├── local/
│   ├── docker-compose.yml    ← postgres + db-admin/db-migrate (Liquibase) + only what interfaces.md needs
│   ├── postgres/init/01-login-users.sh
│   └── wiremock/mappings/    ← stubs for downstream HTTP APIs (when used)
├── scripts/
│   ├── lib/env.sh            ← loads .env + .env_secret, shared helpers
│   ├── infra/{start,stop,restart,status}.sh
│   └── app/{start,stop,restart,status}.sh
└── .run/                     ← git-ignored: app.pid, app.log
```

Templates (copy, then fill `{{…}}`): `.claude/references/common/templates/local/`. Use `env-java` or
`env-python` → `.env`, `env_secret.example` → `.env_secret.example`, and append `gitignore.snippet`
to `.gitignore`.

| Command | Does |
|---|---|
| `scripts/infra/start.sh` | starts the containers, waits for health, runs `admin` then `owner` changelogs |
| `scripts/infra/stop.sh [--purge]` | stops the containers (`--purge` also deletes the data volume) |
| `scripts/infra/restart.sh [--purge]` | stop + start |
| `scripts/infra/status.sh` | container state and health, plus pending database changesets |
| `scripts/app/start.sh` | builds and starts the app in the background, waits for its health endpoint |
| `scripts/app/stop.sh` | SIGTERM (graceful shutdown), SIGKILL after 30 s |
| `scripts/app/restart.sh` | stop + start |
| `scripts/app/status.sh` | running/healthy, with PID and health URL; exit code 0 / 1 / 3 |

## Rules

| ID | Level | Rule |
|---|---|---|
| C-LOCAL-01 | MUST | `local/docker-compose.yml` contains every infrastructure dependency in `interfaces.md` that can run locally (database, cache, broker). External HTTP APIs are stubbed with WireMock. Nothing else. |
| C-LOCAL-02 | MUST | `.env` is committed and lists **every** non-secret variable the app reads (Java `${VAR}` in `application.yaml`, Python `Settings` fields), grouped and commented, with working local values. |
| C-LOCAL-03 | MUST | Secrets live only in `.env_secret`, which is git-ignored. `.env_secret.example` is committed with the same keys and placeholder values. A committed `.env_secret`, or a real secret in any committed file, is a blocker. |
| C-LOCAL-04 | MUST | Keys stay in sync: `.env` ∪ `.env_secret` = the variables the app reads (+ infra-only ones such as `POSTGRES_PASSWORD`). `.env` keys appear in Helm `extraEnv`; `.env_secret` keys appear in Helm `externalSecrets` with the same names (C-HELM-04/05). Adding or removing a variable updates all of them in the same commit. |
| C-LOCAL-05 | MUST | The local schema is built by the same Liquibase changelogs as every environment (`db-admin`, then `db-migrate`, C-SQL-12). The two login users are created by `postgres/init/01-login-users.sh`. |
| C-LOCAL-06 | MUST | Provide the eight scripts above, all sourcing `scripts/lib/env.sh`. Scripts are idempotent, fail with a clear message, and never print secret values. |
| C-LOCAL-07 | MUST | The app runs on the host, not in Compose, through `scripts/app/start.sh`. Java runs the built jar, Python runs `.venv/bin/python -m uvicorn`, so the PID is the app process itself. |
| C-LOCAL-08 | MUST | Pin every image to an explicit version tag (never `latest`). Use the same major versions as deployed environments. |
| C-LOCAL-09 | MUST | Publish container ports on `127.0.0.1` only. |
| C-LOCAL-10 | MUST NOT | Read `.env`/`.env_secret` from code, except Python's `Settings(env_file=…)` (PY-CFG-07), where real environment variables take precedence. Tests never depend on them: Java uses its test config (J-CFG-13), and Python builds `Settings(_env_file=None, …)`. |

## Example — adding a variable (C-LOCAL-04)

A new downstream needs `CARRIER_BASE_URL` and `CARRIER_API_KEY`:

| File | Change |
|---|---|
| `application.yaml` / `Settings` | `base-url: ${CARRIER_BASE_URL}` / `carrier: CarrierSettings` |
| `.env` | `CARRIER_BASE_URL=http://localhost:${WIREMOCK_PORT}` |
| `.env_secret` + `.env_secret.example` | `CARRIER_API_KEY=change-me` |
| `packaging/deployment/values-default.yaml` | `extraEnv.CARRIER_BASE_URL: __OVERRIDE_PER_ENV__` (+ each env file) |
| `packaging/deployment/values-default.yaml` | `externalSecrets.es.<group>.data.CARRIER_API_KEY` |
| `local/wiremock/mappings/carrier-*.json` | stubs used locally |
| test config | a test value for `CARRIER_BASE_URL` |

## Review checklist

- [ ] C-LOCAL-01 Every locally runnable dependency is in Compose. Downstreams are stubbed.
- [ ] C-LOCAL-02/04 `.env` and `.env_secret.example` keys match the app's variables and the Helm values.
- [ ] C-LOCAL-03 `.env_secret` is git-ignored and not committed. No real secrets in committed files.
- [ ] C-LOCAL-05 The local schema comes from `packaging/sql` via Liquibase.
- [ ] C-LOCAL-06 All eight scripts exist and source `scripts/lib/env.sh`.
- [ ] C-LOCAL-08/09 Images are pinned. Ports are bound to 127.0.0.1.
