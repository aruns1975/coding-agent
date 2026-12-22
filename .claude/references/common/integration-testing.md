---
id: common/integration-testing
title: Integration Tests — standalone Cucumber/Gherkin project
code: IT
load_when: creating or changing end-to-end / acceptance / integration tests of a deployed or locally running service; turning requirement scenarios into executable specifications
related: [common/local-development, common/helm-deployment, java25/testing, python/testing]
---

# Integration Tests — standalone Cucumber/Gherkin project

Integration tests are **executable specifications** of the requirement's scenarios, written in Gherkin
and run by Cucumber JVM against a **running** service over its public interfaces (HTTP, plus
read-only database checks where the API can't show the effect). They live in their own project,
`integration-tests/` at the repository root. It has its own build and is not part of the service's
`src/` or build. It is the same for Java and Python services, because it only sees HTTP.

```
{{service-name}}/
├── src/ …                                  ← the service (unit + slice + Testcontainers ITs live there)
└── integration-tests/                      ← standalone Maven project (Java 25, Cucumber JVM, JUnit Platform)
    ├── pom.xml  mvnw  .mvn/
    ├── .env.it                             ← committed: target URL and non-secret settings
    ├── .env.it_secret(.example)            ← tokens per persona, read-only DB password (secret is git-ignored)
    ├── run.sh                              ← run against a running service, with an optional tag expression
    ├── coverage.sh                         ← lists requirement scenarios no feature covers
    └── src/test/
        ├── resources/features/UC-xx-<name>.feature   ← one feature per use case
        └── java/<base>/it/
            ├── RunCucumberTest.java        ← JUnit Platform suite
            ├── support/                    ← ItConfig, ScenarioContext, ApiClient, Hooks
            └── steps/                      ← CommonSteps + one <Area>Steps per feature area
```

Templates (copy, then fill `{{…}}`): `.claude/references/common/templates/integration-tests/`.
They were verified with Maven 3.9 / Java 25 / Cucumber 7.22:
- a dry run binds every step,
- a full run passes against a service that follows the API and error standards,
- the same run fails correctly when given a wrong token.

## Rules

| ID | Level | Rule |
|---|---|---|
| C-IT-01 | MUST | Integration tests live in `integration-tests/` as a standalone Maven project, outside the service's `src/` and build. They depend on the service only through its public interfaces, never on its classes. |
| C-IT-02 | MUST | One `.feature` per use case (`UC-xx-<name>.feature`, tagged `@UC-xx`), one `Scenario` per requirement scenario (titled and tagged `@SC-xx.y`). `coverage.sh` must pass; a scenario that can't be automated is written with `@manual` and a comment saying why. |
| C-IT-03 | MUST | Gherkin is declarative business language: actors, intent and outcomes. No URLs, JSON, SQL, status codes in `Given`/`When`, or UI terms. At most about 7 steps per scenario. Use `Background` for shared setup, `Scenario Outline` + `Examples` for data variations, and data tables for structured input. |
| C-IT-04 | MUST | Every request goes through `ApiClient`: the persona's bearer token, a per-scenario `X-Request-Id`, and `X-Source-System: integration-tests` (J-HDR / PY-HDR). |
| C-IT-05 | MUST | Scenarios are independent and repeatable in shared environments. Data uses run-unique values (`ScenarioContext.unique("REF-1")`). No scenario depends on another's data or on execution order. Nothing is deleted except data the scenario created. |
| C-IT-06 | MUST | Assert observable outcomes: status, `Location`, body, the problem+json `code` and the echoed `requestId`. A database check uses a login in `read_only_role` and only verifies what the API can't show. Never write to the database. |
| C-IT-07 | MUST | Tags: `@UC-xx`, `@SC-xx.y`, `@smoke` (fast post-deploy subset), `@wip` and `@manual` (excluded by default), `@destructive` (never in shared environments). CI runs `@smoke` after every deploy to dev/qat, and the full suite nightly and before a prod release. |
| C-IT-08 | MUST | The target comes only from `IT_*` environment variables (`ItConfig`). Locally they come from `.env.it`/`.env.it_secret` (git-ignored, with a committed `.example`); in CI from the secret store. Tokens are `IT_TOKEN_<PERSONA>`. Never hard-code URLs or credentials, and never target production. |
| C-IT-09 | MUST | A failed scenario attaches the last response and logs its `X-Request-Id`, so the service logs for that scenario can be found. Reports: `target/cucumber-report.html`, `cucumber.json`, `rerun.txt`. |
| C-IT-10 | MUST | Asynchronous outcomes (events, Kafka, eventual consistency) are awaited with Awaitility and `IT_ASYNC_TIMEOUT_SECONDS`, never with `Thread.sleep`. |
| C-IT-11 | MUST | Step definitions are thin: build the request, call `ApiClient`, assert with AssertJ. Shared behaviour goes in `support/`. Steps are reused across features through Cucumber expressions, never copied. |
| C-IT-12 | MUST NOT | Duplicate the service's own tests: no business-rule permutations already covered by unit tests. Integration tests prove the deployed wiring, contracts and happy/failure paths end to end. |

## Example — a good and a bad scenario (C-IT-03)

```gherkin
# ❌ implementation detail, order-dependent, not declarative
Scenario: create
  Given I POST {"reference":"ABC"} to /api/v1/shipments
  Then status is 201
  And the row exists in table shipment

# ✅
@SC-01.1 @smoke
Scenario: SC-01.1 A valid shipment is booked
  Given I am signed in as "shipper"
  When I book a shipment with reference "REF-1" from "Chennai" to "Bangalore" for pickup tomorrow
  Then the shipment is created with status "BOOKED"
  And I can retrieve it by its id
```

## Running

| Where | How |
|---|---|
| Local | `scripts/infra/start.sh && scripts/app/start.sh`, then `integration-tests/run.sh` (or `run.sh "@SC-01.2"`) |
| Dry run (are all steps bound?) | `cd integration-tests && ./mvnw test -Dcucumber.execution.dry-run=true` |
| CI after deploy | `integration-tests/run.sh "@smoke"` with `IT_*` from the secret store; the report is published as an artifact |
| Coverage | `integration-tests/coverage.sh` (fails if a requirement scenario has no feature scenario) |

## Review checklist

- [ ] C-IT-01 Tests are in `integration-tests/` with their own `pom.xml`, and don't import service code.
- [ ] C-IT-02 Every touched `SC` has a tagged scenario. `coverage.sh` passes.
- [ ] C-IT-03 Steps are declarative. Outlines are used for variations.
- [ ] C-IT-05 Data is run-unique. Scenarios run in any order.
- [ ] C-IT-08 No URLs, tokens or passwords in code or features. `.env.it_secret` isn't committed.
- [ ] C-IT-10 No `Thread.sleep`.
