# {{Service name}} — Low-Level Design

Standards: `.claude/references/{{lang}}`. Rule IDs cited inline. Entities: `entities.md`.
Interfaces: `interfaces.md`.

## 1. Module layout

```
{{base.package}}/
├── {{feature}}/api/            {{Feature}}Controller, request/response records
├── {{feature}}/service/        {{Feature}}Service (use cases), step beans ({{Ledger}}, {{Notifier}})
├── {{feature}}/domain/         entities, value objects, state enums
├── {{feature}}/persistence/    repositories, projections
└── {{feature}}/client/         @HttpExchange interfaces
```

## 2. Use cases

### UC-01 {{Transfer funds}}

**Endpoint**

| Method | Path | Request | Response | Success | Permissions |
|---|---|---|---|---|---|
| POST | `/api/v1/{{resources}}` | `{{Create…Request}}` | `{{…Response}}` | 201 + `Location` | `hasRole('{{ROLE}}')` |

**Classes**

| Layer | Class / method | Responsibility | Standard |
|---|---|---|---|
| api | `{{Controller}}.create(...)` | validate, delegate, map | J-API-04/05 |
| service | `{{Service}}.{{useCase}}(...)` `@PublishOutcome("{{EntityAction}}")` | orchestrate steps, no retry | J-RETRY-02, J-EVT-12 |
| service (step) | `{{Ledger}}.post(...)` `@Retryable` + `TransactionTemplate` | one DB transaction | J-RETRY-03 |

**Sequence (main flow)**

```mermaid
sequenceDiagram
    actor U as {{Actor}}
    participant C as Controller
    participant S as Service
    participant L as Ledger (step, @Retryable)
    participant DB as Database
    U->>C: POST /api/v1/{{resources}}
    C->>S: {{useCase}}(cmd)
    S->>S: validate (BR-01, BR-02)
    S->>L: post(instruction)
    rect rgb(235,245,255)
    note over L,DB: one transaction — retried as a unit
    L->>DB: debit, credit, entries
    end
    L-->>S: receipt
    S-->>C: receipt  (OperationSucceeded "{{EntityAction}}Succeeded")
    C-->>U: 201 Created
```

**Failures**

| Scenario | Condition | ErrorType / status | Retryable | Rule |
|---|---|---|---|---|
| SC-01.2 | {{insufficient balance}} | `BUSINESS_RULE_VIOLATED` / 422 | no | BR-03 |
| SC-01.5 | {{DB connection lost}} | (DataAccess) → retried, then 503 | yes | J-ERR-08 |

**Idempotency:** {{key, where created, how duplicates are detected}} (J-RETRY-08)
**Tenancy:** {{which queries filter by tenant}} (J-SEC-04)
**Events:** `{{EntityAction}}` with `@EventKey(value="{{id}}", log=true)`, listeners: {{…}} (J-EVT)

## 3. Configuration & secrets

| Property (record field) | Env var | Default | Secret | Used by |
|---|---|---|---|---|
| `app.{{feature}}.base-url` | `APP_{{FEATURE}}_BASE_URL` | — (per env) | no | IF-03 |
| — | `DB_PASSWORD` | — | yes (external secret) | IF-02 |

## 4. Observability

| Signal | Name / field | Type | Source |
|---|---|---|---|
| Log key | `{{entity}}Id` | key-value | J-OBS-15 |
| Metric | `{{domain}}.{{entity}}.{{action}}` | counter / timer | J-OBS-08 |

## 5. Test plan

| Scenario | Test type | Test class / method |
|---|---|---|
| SC-01.1 | integration (Testcontainers) | `{{…}}IT.transfersFunds` |
| SC-01.2 | unit | `{{…}}ServiceTest.rejectsInsufficientBalance` |

## Change log

| Date | Change | Caused by |
|---|---|---|
| {{YYYY-MM-DD}} | Initial design | {{UC-01…}} |
