# {{Service name}} — Entities

Persistent business objects. Relationships between them: `entity_relationship.md`.
Common columns on every entity unless stated: `id`, `tenant_id`, `version` (optimistic lock),
`created_at`, `updated_at` (timestamptz, J-JPA-13).

## Overview

| ID | Entity | Table | Aggregate root | Tenant-owned | Serves |
|---|---|---|---|---|---|
| E-01 | {{Account}} | `{{account}}` | yes | yes | UC-01 |

---

## E-01 {{Account}}

{{One or two sentences: what it represents in the business.}}

**Attributes**

| Attribute | Column | Type | Null | Constraints | Notes / rule |
|---|---|---|---|---|---|
| id | `id` | UUID (v7) | no | PK | J-JPA-11 |
| tenantId | `tenant_id` | varchar(64) | no | — | J-SEC-04 |
| {{accountNumber}} | `{{account_number}}` | varchar(34) | no | unique (tenant_id, account_number) | BR-01 |
| {{balance}} | `{{balance}}` | numeric(19,2) | no | ≥ 0 | BR-03 |
| {{status}} | `{{status}}` | varchar(16) enum | no | see lifecycle | J-JPA-06 |
| version | `version` | bigint | no | `@Version` | J-JPA-07 |

**Value objects**: {{Money(amount, currency) embedded as amount/currency columns}}

**Indexes**

| Index | Columns | Query it serves |
|---|---|---|
| `ux_{{account}}_tenant_number` | (tenant_id, account_number) | find by number (UC-01) |

**Lifecycle**

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: open (UC-03)
    ACTIVE --> FROZEN: freeze (UC-04)
    FROZEN --> ACTIVE: unfreeze
    ACTIVE --> CLOSED: close (balance = 0, BR-07)
```

**Invariants**: {{BR-03 balance never negative; BR-07 closed accounts accept no postings}}
**Created / changed by**: {{UC-03 create; UC-01 balance; UC-04 status}}
**Retention / deletion**: {{soft delete? archive after N years? — or "not specified (Q-xx)"}}

## Change log

| Date | Change | Caused by |
|---|---|---|
| {{YYYY-MM-DD}} | Initial | {{UC-…}} |
