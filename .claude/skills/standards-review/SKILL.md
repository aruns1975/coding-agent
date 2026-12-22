---
name: standards-review
description: Reviews a change (branch diff, uncommitted changes, or given paths) against the engineering standards in .claude/references, the design in documentation/design and the requirement in documentation/requirement — code, tests, Liquibase SQL in packaging/sql, Docker and Helm artifacts — and writes a verified, rule-cited review report to documentation/review/ with a verdict.
when_to_use: When asked to review code, a branch, a PR or a change; before merging; after the developer agent finishes a use case.
argument-hint: "[base-ref | path…]  (default: the current branch against main, plus uncommitted changes)"
allowed-tools: Read Glob Grep Bash Write
---

# Standards Review

Reviews **what changed**, not the whole repository. Every finding cites the rule it breaks (a
standards rule ID, a design element or a requirement ID) and is verified before it is reported. The
reviewer never edits code. It writes one report and returns the verdict.

## Step 0 — Scope

1. **Find the change.**
   - With no argument: `git diff --name-status main...HEAD`, plus `git status --porcelain` for
     uncommitted work.
   - With a base ref: diff against that.
   - With paths: review those files in full.
   - Empty change: say so and stop.
2. Read the diff with context (`git diff -U10 <base>...HEAD -- <file>`). Read a whole file only
   when the diff alone can't settle a finding.
3. **Language.** `pom.xml` means `java25`; `pyproject.toml` means `python`. Then read
   `.claude/references/<lang>/INDEX.md`.

## Step 1 — Load only the standards the change touches

| Changed files | Load |
|---|---|
| any source file | language-features, code-style (+ type-safety for Python) |
| controllers / routers, DTOs | rest-api or fastapi-api, request-context-headers, authentication |
| services, steps, listeners | error-handling, retry, operation-events, authentication |
| entities / models, repositories | persistence-jpa or persistence, ../common/database-schema |
| `packaging/sql/**` | ../common/database-schema |
| HTTP clients, async/parallel code | http-clients / async-concurrency, concurrency, task-executor / context-propagation |
| config (`application.yaml`, `Settings`) | configuration, security |
| logging, metrics | observability |
| tests | testing |
| `pom.xml` / `pyproject.toml` | maven-build / packaging-tooling |
| `packaging/docker/**` | container-image |
| `packaging/deployment/**` | ../common/helm-deployment |
| `.env`, `.env_secret.example`, `local/**`, `scripts/**`, `.gitignore` | ../common/local-development |
| `integration-tests/**` | ../common/integration-testing |

If `documentation/design/` exists, also read the LLD sections and the `E`/`R`/`IF` entries for the
use cases the change touches. If `documentation/requirement/` exists, read the `SC` list for those
use cases.

## Step 2 — Review dimensions

Check every changed file on each dimension that applies:

1. **Correctness.** Logic errors, unhandled cases, broken invariants (`BR`), races, resource leaks,
   wrong transaction or retry boundaries, swallowed errors, timezone and money handling.
2. **Standards.** Each loaded doc's rules and its **Review checklist**.
3. **Security.** Authn/authz on new operations, tenant filtering, input validation, secrets and
   PII in code, logs, tests or config, injection, SSRF.
4. **Design conformance.** Endpoints, classes, events, `ErrorType`s and retryability as in the LLD.
   Entities match `entities.md`. Relationships match `entity_relationship.md`. A deviation is a
   finding unless the code comments explain it.
5. **Tests.** Every `SC` of the touched use cases has the test type the LLD names, and failure paths
   are covered. Tests aren't weakened (`@Disabled`, `skip`, lowered thresholds, broad mocks).
6. **Schema (SQL ⇄ model).**
   - A released changeset is **edited or deleted**: any `-` line inside a changeset that exists on
     the base branch breaks C-SQL-05. This is a blocker.
   - Every new table, sequence and type has its owner plus the `app_role`, `read_only_role` and
     `support_role` grants (C-SQL-07).
   - FKs appear only in `90_reference`. Every FK column is indexed (C-SQL-08).
   - Destructive changes are expand/contract. Online DDL is used on populated tables (C-SQL-09/10).
   - Every entity/model change has a matching SQL change, and the other way round (C-SQL-13).
7. **Local setup.**
   - `git ls-files .env_secret` is empty, and no committed file holds a real secret (C-LOCAL-03, blocker).
   - Every variable the app reads has a value in `.env` or `.env_secret.example`, a test value, and a
     Helm entry (C-LOCAL-04, J-CFG-13).
   - Java `application.yaml` has no inline defaults for environment values (J-CFG-02).
   - New dependencies are in `local/docker-compose.yml` or have WireMock stubs (C-LOCAL-01).
8. **Packaging sync.**
   - A new `${VAR}`/`Settings` field without a default is present in `values-default.yaml` and in
     every env file; secrets go through `externalSecrets` (C-HELM-04/05).
   - New API base paths appear in the ingress paths (C-HELM-13).
   - Port or runtime changes are reflected in the probes and the Dockerfile.

**Quick mechanical scans.** Run these on the changed files only. Each hit is a *candidate*; verify it
in Step 3.

| Java | Python |
|---|---|
| `@Value(`, `getProperty(`, `Executors.new`, `new Thread(`, `ThreadLocal`, `parallelStream()`, `CompletableFuture.supplyAsync(` without an executor, `@Retryable` + `@Transactional` on the same method, `SecurityContextHolder` outside `security/`/`context/`, `catch (Exception` outside boundaries, `System.out` | `os.getenv`, `os.environ`, `run_in_executor`, `HTTPException` in `service.py`, `tenacity.retry`, `jwt.decode` outside `core/auth.py`, `create_all`, `except Exception:` followed by `pass`, `print(`, `# type: ignore`, `# noqa` without a reason |

## Step 3 — Verify before reporting (mandatory)

For each candidate finding:
- Re-read the exact lines and enough surrounding code to be sure. Check whether a standard
  explicitly allows the pattern, or a comment justifies it.
- Write down the concrete failure: given *this* input or state, *this* goes wrong. If you can't
  state one, it's a question, not a finding.
- Drop duplicates. Report a repeated issue once, with all its locations.

Never report style preferences that no standard records. List them as "nits", or leave them out.

## Step 4 — Severity and verdict

| Severity | Meaning | Examples |
|---|---|---|
| **Blocker** | Must not merge: data loss, security hole, broken deploy | edited released changeset, missing tenant filter, secret in code, `@Value`, missing auth on a new endpoint |
| **Major** | Wrong behaviour or a MUST rule broken | retry on a business method, missing grant, SC without a test, design deviation, context propagated by hand |
| **Minor** | SHOULD rule, maintainability, missing log/metric | non-constant log message, missing `log=True` on an ID key |
| **Nit** | Optional polish | naming, comment wording |

Verdicts:
- **Request changes** if there is any blocker or major.
- **Approve with comments** if there are only minors or nits.
- **Approve** if nothing was found.

## Step 5 — Report

Write `documentation/review/review_<YYYY-MM-DD>_<branch-with-slashes-as-dashes>.md`, overwriting a
same-day report for the same branch:

```markdown
# Review — <branch> vs <base> (<date>)

**Verdict:** Request changes · 1 blocker · 2 major · 1 minor · 0 nits
**Scope:** <n> files (<lang>) · standards loaded: <doc list> · design: <UC ids or "none">
**Gate:** <commands run and result, or "not run">

## Findings

### F-01 · Blocker · C-SQL-05 · packaging/sql/owner/sql/03_tables/shipment.sql:14
**What:** the released changeset `shipment-001-create` was edited to add `eta`.
**Why it matters:** the checksum changes, so `update` fails in every environment that already ran it.
**Fix:** revert the edit; append `shipment-002-add-eta` with `ALTER TABLE … ADD COLUMN eta`.

## Traceability
| SC | Test found | Status |
|---|---|---|

## Checked, no findings
<dimensions and docs that were reviewed and are clean>
```

Each finding gives the location as `path:line`, the rule ID, what is wrong, why it matters (the
concrete failure from Step 3), and a fix precise enough to apply without re-reading the standard.

**Gate (optional):** if the toolchain is available and the user didn't say otherwise, run the
quality gate (`./mvnw -q verify`, or `uv run ruff check && uv run mypy src tests && uv run pytest`)
and record the result. A failing gate is a blocker. Never fix the failure yourself.

## Finish

Report in eight lines or fewer:
- the verdict and the counts,
- the report path,
- the blockers and majors as one line each (`F-01 C-SQL-05 shipment.sql:14 edited released changeset`).
