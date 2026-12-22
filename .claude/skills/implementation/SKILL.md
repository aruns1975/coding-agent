---
name: implementation
description: Implements application code (Java 25 / Spring Boot 4 or Python 3.13 / FastAPI) strictly by the engineering standards in .claude/references — scaffolds a new service, implements use cases from documentation/design/low_level_design.md, or makes a focused change/bug fix — with tests, a green quality gate, and packaging kept in sync.
when_to_use: When asked to write, implement, scaffold, change or fix application code in a Java or Python service; after architecture-design has produced the LLD for the use cases to implement.
argument-hint: "scaffold | UC-01[,UC-02…] | change \"<description>\""
allowed-tools: Read Write Edit Glob Grep Bash
---

# Implementation

Writes production code and tests that follow the standards **by construction**. The standards in
`.claude/references` decide how code is written. The design documents decide what is written.
Habit, older conventions and other skills decide neither.

## Modes

| `$ARGUMENTS` | Mode | Input |
|---|---|---|
| `scaffold` | Create a new service skeleton with all standard infrastructure | HLD + LLD §1, or the user's description |
| `UC-01[,UC-02…]` | Implement use cases | LLD sections for those UCs + the entities/interfaces they reference |
| `change "<text>"` | Focused feature change or bug fix | the description, plus the LLD if it covers the area |

With no argument: `scaffold` if there's no `pom.xml`/`pyproject.toml`, otherwise ask which mode.

## Step 0 — Load only what the task needs

1. **Language.** `pom.xml` means `java25`; `pyproject.toml` means `python`. In `scaffold` mode, use the
   HLD's stack line.
2. Read `.claude/references/<lang>/INDEX.md`. Pick the **Task → Docs** rows that match the work.
   Then load docs **per file you are about to write**, not all at once:

   | Writing… | Load (Java) | Load (Python) |
   |---|---|---|
   | any code | language-features, code-style (always) | language-features, code-style, type-safety (always) |
   | controller / router, DTOs | rest-api, request-context-headers | fastapi-api, request-context-headers |
   | service / use case | error-handling, operation-events, authentication | error-handling, operation-events, authentication |
   | retryable step (DB tx, HTTP, Kafka) | retry, error-handling | retry, error-handling |
   | entity, repository | persistence-jpa | persistence |
   | SQL in `packaging/sql` | ../common/database-schema | ../common/database-schema |
   | outbound client | http-clients, retry | async-concurrency, retry |
   | parallel / async work, listeners | concurrency, task-executor, operation-events | async-concurrency, context-propagation, operation-events |
   | config properties, `.env` files | configuration, ../common/local-development | configuration, ../common/local-development |
   | local infra, run scripts | ../common/local-development | ../common/local-development |
   | logs, metrics | observability | observability |
   | tests | testing | testing |
   | pom / dependencies | maven-build | packaging-tooling |

3. Read **only the slices of the design you need**: the LLD section of each UC being implemented,
   and the `E-xx` and `IF-xx` entries it references. Don't load whole documents when a section
   will do.
4. Code must compile against the versions pinned in the INDEX baseline. When unsure of a library
   API, check current docs (Context7) before writing. Never guess a signature.

## Step 1 — Plan (write it down before coding)

List the files to create or change, the LLD element each one implements, and the doc/rule IDs that
govern it. In `change` mode, first find and read the existing code. The plan touches the fewest
files that do the job.

## Step 2 — Scaffold (mode `scaffold` only)

Follow the INDEX row "Scaffold a new service" in order. Create from the docs' templates:
- **Build file:** `pom.xml` + Maven wrapper (Java), or `pyproject.toml` + `uv.lock` (Python).
- **Package layout:** as in project-structure.
- **Config:** `application.yaml` or `Settings`.
- **Infrastructure (Java), created once:**
  - `common/error`
  - `common/concurrent` (executors and interceptors)
  - `context` (filters, holder, propagator, headers)
  - `security` (`Caller`, converter, `SecurityConfig`, `SecurityContextInterceptor`)
  - `common/events` (operation-events-infra)
  - `common/retry`
  - `ConfigurationRulesTest` and `EventRulesTest`
- **Infrastructure (Python):** `core/` (settings, logging, db, http, context, context_middleware,
  auth, health, metrics) and `common/` (errors, events from `templates/common/events.py`,
  outcome_logging, retry, schemas), plus `test_event_rules`.

Create the local development setup from `.claude/references/common/templates/local/`
(`common/local-development.md`):
- `local/docker-compose.yml`, with only the dependencies `interfaces.md` lists
- `.env` (from `env-java`/`env-python`) and `.env_secret.example`, plus a local `.env_secret` with
  generated passwords
- the `.gitignore` lines
- `scripts/lib/env.sh` and the eight `scripts/{app,infra}/*.sh`

If the service has a database, create the `packaging/sql` skeleton from
`.claude/references/common/templates/sql/`: `properties.yaml` (schema), `changelog-test.yaml`,
`run-liquibase.sh`, the whole `admin/` folder and `owner/changelog.yaml`. Then follow the `packaging`
skill in mode `init`. A scaffold must pass the quality gate (Step 5)
before any use case is added.

## Step 3 — Implement (modes `UC-…` and `change`)

Work in this order for each use case, so each layer compiles against the one below it:

1. **Schema (SQL first):** generate the Liquibase SQL in `packaging/sql` from `entities.md` and
   `entity_relationship.md`, following `common/database-schema.md` and its templates:

   | Design element | File | What goes in it |
   |---|---|---|
   | enum / state type of an entity | `owner/sql/01_types/<type>.sql` | `CREATE TYPE`, owner, `USAGE` grants |
   | sequence-backed attribute | `owner/sql/02_sequences/<sequence>.sql` | `CREATE SEQUENCE`, owner, `USAGE, SELECT` → app, `SELECT` → read-only/support |
   | entity `E-xx` | `owner/sql/03_tables/<table>.sql` | columns, PK, UNIQUE, CHECK, NOT NULL, comment, owner, `SELECT, INSERT, UPDATE, DELETE` → app, `SELECT` → read-only/support |
   | entity's "Indexes" rows + every FK column | `owner/sql/04_indexes/<table>_indexes.sql` | one `CREATE INDEX` per row, commented with the query it serves |
   | relationship `R-xx` (FK owner side) | `owner/sql/90_reference/<table>_fk.sql` | `ADD CONSTRAINT fk_…` with the R-xx delete behaviour |

   - **New object:** create its file with changeset `-001-create`.
   - **Changed object:** **append** the next changeset (`-00n-<desc>`) to its existing file.
     Never edit a released changeset. Destructive changes use expand → contract (C-SQL-09).
     Indexes and FKs on populated tables are added online (C-SQL-10).
   - Every changeset carries the ticket ID in `--comment:` and has a `--rollback`.
   - Change the entity/model and the SQL in the same run, so `ddl-auto: validate` (Java) and the
     integration tests (both languages, built from `changelog-test.yaml`) prove they agree.
2. **Domain:** entities, value objects, state enums, and invariants from the `BR`s.
3. **Persistence:** repositories, projections, tenant-filtered queries.
4. **Steps and clients:** `@HttpExchange` clients, retryable step beans (one transaction or one
   external call each), and failure translation to `ErrorType`.
5. **Service:** the use-case method. It orchestrates steps, carries `@PublishOutcome`/`@EventKey`
   and `@PreAuthorize`, and does no retries.
6. **API:** controller or router and request/response records, exactly as in the LLD endpoint table.
7. **Configuration:** new `@ConfigurationProperties`/`Settings` fields from the LLD's
   "Configuration & secrets" table. Java values are `${VAR}` with no default (J-CFG-02). Add each
   variable everywhere in the same run (C-LOCAL-04):
   - `.env` (or `.env_secret` and `.env_secret.example` for secrets)
   - the test config (J-CFG-13 / `TEST_SETTINGS`)
   - Helm `extraEnv` or `externalSecrets`

   A new dependency (cache, broker, downstream) also gets its Compose service or WireMock stubs.
8. **Tests:** every `SC` in the LLD test plan gets the test type it names. Use the templates from
   testing / retry / operation-events / authentication.

## Step 4 — Hard rules while coding

- **Follow the standards.** If a standard and the LLD conflict, stop and report it. Don't pick
  silently.
- **Never weaken a check to get to green.** No `@Disabled`, `@SuppressWarnings`, `# type: ignore`,
  `# noqa`, skipped tests, lowered coverage thresholds, or excluded ArchUnit rules, unless a
  standard explicitly allows it.
- **No new dependency** beyond what the standards' build templates list, unless the LLD names it.
  Report every addition.
- **No secrets, hosts or environment values in code or tests.** They come from config (J-CFG / PY-CFG).
- **Stay in scope.** Don't touch code outside the plan. Match the surrounding code's naming and
  comment density. No drive-by refactors.
- **No git operations.** No commits, branches or pushes. The user (or the release flow) commits.
- **Don't edit the design or requirement docs.** Deviations and gaps go in the report.

## Step 5 — Quality gate (must be green before finishing)

| Java | Python |
|---|---|
| `./mvnw -q spotless:apply` | `uv run ruff format` |
| `./mvnw verify` (unit + IT + ArchUnit + JaCoCo) | `uv run ruff check --fix && uv run mypy src tests && uv run pytest` |

If it fails, read the failure, fix the **code** (not the check), and re-run. After 5 failing rounds
on the same problem, stop and report the failure output verbatim. If the toolchain or Docker (for
Testcontainers) is unavailable, say exactly which part of the gate didn't run. Never claim it passed.

## Step 6 — Self-review and packaging

1. Go through the **Review checklist** of every doc you loaded, against the changed files. Fix
   misses. For SQL, also check that every new table, sequence and type file has its owner and all
   three grant lines, and that no FK appears outside `90_reference`.
2. If config properties, secrets, API base paths, ports or the runtime version changed, follow the
   `packaging` skill in mode `sync`.
3. If Docker is available, run `scripts/infra/start.sh`, `scripts/app/start.sh` and
   `scripts/app/status.sh`, then `scripts/app/stop.sh`. This proves the service starts with only
   `.env`/`.env_secret` and the local schema. Report the result, or that Docker wasn't available.

## Report

Keep it to 12 lines or fewer:
- the mode, and the UCs/SCs implemented,
- the files created or changed (grouped by layer, including `packaging/sql`),
- the tests added, and the gate result with the commands run,
- the dependencies added, and any packaging changes,
- deviations from the LLD and standard conflicts (with rule IDs),
- the open items.
