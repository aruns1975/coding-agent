---
name: integration-testing
description: Creates and maintains the standalone integration-test project (integration-tests/, Cucumber JVM + Gherkin) that verifies a running Java or Python service end to end — features from the requirement scenarios, step definitions from the interface contracts — and runs it against the local or a deployed environment.
when_to_use: After a use case is implemented (or designed), when asked for integration / acceptance / end-to-end / BDD / Cucumber / Gherkin tests, when requirement scenarios change, or to run the integration suite.
argument-hint: "init | UC-01[,UC-02…] | sync | run [tag-expression]"
allowed-tools: Read Write Edit Glob Grep Bash
---

# Integration Testing (Cucumber + Gherkin)

Turns the requirement's scenarios into executable Gherkin specifications and runs them against a
**running** service. The rules and templates are in `.claude/references/common/integration-testing.md`
and `.claude/references/common/templates/integration-tests/`. Read the standard first; never
restate it here.

| `$ARGUMENTS` | Mode |
|---|---|
| `init` | create `integration-tests/` (only if missing) |
| `UC-01[,…]` | write or extend the features and steps for those use cases |
| `sync` | bring features in line with changed requirement scenarios and interface contracts |
| `run [tags]` | run the suite (default tags: `not @wip and not @manual`) |

With no argument: `init` if `integration-tests/` is missing, otherwise `sync`.

## Inputs (read only the slices you need)

| Source | Used for |
|---|---|
| `documentation/requirement/summary.md` + `details_requirement.md` §UC-xx | scenarios (`SC`), their Given/When/Then, examples, actors → personas |
| `documentation/design/interfaces.md` §IF-xx (inbound) | endpoints, request/response fields, error codes, auth (personas and roles) |
| `documentation/design/low_level_design.md` §UC-xx | failure table (`ErrorType`, status), events, idempotency |
| `.env`, `scripts/` | the local URL and how to start the service |

If the requirement documents are missing, stop and say that `requirement_analyser` must run first.
Integration tests specify **required** behaviour, not the behaviour the code happens to have.

## Mode `init`

1. Copy the template into `integration-tests/`. Fill `{{groupId}}`, `{{service-name}}`,
   `{{base.package}}`/path, `{{db}}`.
2. Generate the Maven wrapper (`mvn -N wrapper:wrapper` inside `integration-tests/`).
3. Append `gitignore.snippet` to the repo's `.gitignore`, and create a local `.env.it_secret` from the
   example.
4. Remove the template's example feature and steps once the first real use case is written.

## Mode `UC-xx` — write features and steps

For each use case:

1. **Feature.** Write `features/UC-xx-<kebab-name>.feature`, tagged `@UC-xx`.
   - Title: `UC-xx <use-case title>`. Add the user story, and a comment linking the requirement
     section and the `IF`.
   - Shared setup (persona) goes in `Background`.
2. **One scenario per `SC`.** Title `SC-xx.y <scenario title>`, tagged `@SC-xx.y`.
   - Translate the requirement's example into declarative steps (C-IT-03).
   - Concrete values become readable aliases (`"REF-1"`) that `ScenarioContext.unique` makes
     run-unique.
   - Validation variations become one `Scenario Outline`.
   - Tag the happy path of each UC `@smoke`.
3. **Steps.** Reuse an existing step wherever its wording fits; check with a dry run before writing
   new ones. New steps go in `steps/<Area>Steps.java`.
   - Requests go through `ApiClient`, assertions use AssertJ, and anything asynchronous uses
     Awaitility (C-IT-10).
   - Expected status and `code` come from the LLD failure table.
4. **Personas.** Each new persona needs `IT_TOKEN_<PERSONA>` in `.env.it_secret.example`, with a
   comment naming the roles it must have.
5. **Not automatable** (manual check, third-party UI): write the scenario with `@manual` and a
   comment saying why.

## Mode `sync`

1. Compare the `SC` IDs in `summary.md` with the `@SC` tags (`coverage.sh`).
   - Add missing scenarios.
   - Update scenarios whose requirement or example changed (`(changed)` in the requirement docs).
   - For `(removed)` ones, delete the scenario.
2. Compare the step definitions with `interfaces.md`: paths, fields and error codes. Fix drift in the
   step code, not in the Gherkin, unless the behaviour itself changed.

## Verify (every mode except `run`)

1. **Dry run:** `./mvnw -q test -Dcucumber.execution.dry-run=true`. Every step must be bound, with
   no undefined or ambiguous steps.
2. **Coverage:** `./coverage.sh`.
3. **Real run.** If the service can run locally (Docker available), run `scripts/infra/start.sh`,
   then `scripts/app/start.sh`, then `integration-tests/run.sh`.
   - Report the result. Stop only the app you started.
   - A scenario that fails because the **service** is wrong is a finding to report, not something
     to "fix" by changing the expectation.

## Mode `run`

Run `integration-tests/run.sh "<tags>"` against the target in `IT_BASE_URL`. On failure, report each
failed scenario with its `X-Request-Id`, the assertion message, and the report path. Never change
tests to make a run pass.

## Report

Keep it to 8 lines or fewer:
- the mode,
- the features and scenarios added or changed,
- the new steps and personas,
- the dry-run, coverage and real-run results (with the tag expression),
- the scenarios marked `@manual`, and any failures that point at the service.
