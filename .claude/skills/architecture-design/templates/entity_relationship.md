# {{Service name}} — Entity Relationships

Must match `entities.md` exactly: same entities, same keys. Updated in the same run whenever an
entity's identity, references or cardinalities change.

## Diagram

```mermaid
erDiagram
    ACCOUNT ||--o{ LEDGER_ENTRY : "is posted to"
    TRANSFER ||--|{ LEDGER_ENTRY : "produces (2)"
    ACCOUNT {
        uuid id PK
        string tenant_id
        string account_number UK
        decimal balance
    }
    LEDGER_ENTRY {
        uuid id PK
        uuid account_id FK
        uuid transfer_id FK
        string direction
        decimal amount
    }
    TRANSFER {
        uuid id PK
        string tenant_id
        string status
    }
```

## Relationships

| ID | From → To | Cardinality | Owning side / FK | Fetch | Cascade | On delete of parent | Business rule |
|---|---|---|---|---|---|---|---|
| R-01 | {{Account}} → {{LedgerEntry}} | 1 : 0..* | `ledger_entry.account_id` | LAZY | none | restrict (entries are immutable) | BR-05 |
| R-02 | {{Transfer}} → {{LedgerEntry}} | 1 : 2 | `ledger_entry.transfer_id` | LAZY | persist | restrict | BR-02 |

## Cross-aggregate references

{{References between aggregates are by ID only (no object navigation), e.g. LedgerEntry holds
accountId. List them and why.}}

## Tenancy

{{Every relationship stays within one tenant; FK targets carry the same tenant_id. How it is
enforced (composite FK, service check, or both).}}

## Change log

| Date | Change | Caused by |
|---|---|---|
| {{YYYY-MM-DD}} | Initial | {{UC-…}} |
