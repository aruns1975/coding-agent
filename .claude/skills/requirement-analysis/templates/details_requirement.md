# {{Requirement title}} — Detailed Requirement

| | |
|---|---|
| Source | `documentation/requirement/source.md` ({{ticket ID or "pasted text"}}) |
| Analysed on | {{YYYY-MM-DD}} |
| Status | Draft / Reviewed |

## 1. Overview

{{Two or three sentences: what problem this solves and for whom.}}

### 1.1 In scope
- {{…}}

### 1.2 Out of scope
- {{…}}

## 2. Source statements

| ID | Statement (verbatim) |
|---|---|
| S-1 | {{…}} |

## 3. Glossary

| Term | Meaning |
|---|---|
| {{Term}} | {{Definition, as used in this requirement}} |

## 4. Actors

| Actor | Type (person / role / system) | Goal |
|---|---|---|
| {{Account holder}} | role | {{Move money between own accounts}} |

## 5. Use cases

### UC-01 {{Verb noun, e.g. Transfer funds}}

| | |
|---|---|
| Actor | {{…}} |
| Trigger | {{…}} |
| Preconditions | {{…}} |
| Postconditions (success) | {{…}} |
| Postconditions (failure) | {{…}} |
| Source | {{S-1, S-3}} |

**Main flow**
1. {{…}}
2. {{…}}

**Alternate flows**
- **A1 {{name}}** (at step {{n}}): {{…}}

**Business rules**

| ID | Rule | Source |
|---|---|---|
| BR-01 | {{…}} | {{S-2}} |

**Data**

| Direction | Field | Type / format | Required | Rules |
|---|---|---|---|---|
| In | {{amount}} | {{decimal, 2 dp, > 0}} | yes | {{BR-02}} |
| Out | {{…}} | {{…}} | {{…}} | {{…}} |

**Scenarios**

#### SC-01.1 {{Happy path name}} — *happy path*

{{One-paragraph explanation of the path and why it matters.}}

| | Example |
|---|---|
| Given | {{state before, with concrete values}} |
| When | {{action, with concrete input}} |
| Then | {{outcome and state after, with concrete values}} |

#### SC-01.2 {{Failure name}} — *business rule violation*

{{Explanation.}}

| | Example |
|---|---|
| Given | {{…}} |
| When | {{…}} |
| Then | {{…}} |

**Acceptance criteria**
- **AC-01.1** (SC-01.1) Given {{…}}, when {{…}}, then {{…}}.
- **AC-01.2** (SC-01.2) Given {{…}}, when {{…}}, then {{…}}.

**Non-functional**
- {{latency, volume, audit, availability; or "None stated"}}

## 6. Cross-cutting concerns

| Concern | Requirement | Source |
|---|---|---|
| Security / permissions | {{…}} | {{…}} |
| Tenancy | {{…}} | {{…}} |
| Audit / events | {{…}} | {{…}} |
| Idempotency | {{…}} | {{…}} |

## 7. Open questions

| ID | Question | Why it matters | Suggested default | Blocks design? |
|---|---|---|---|---|
| Q-01 | {{…}} | {{…}} | {{…}} | yes / no |

## 8. Assumptions

| ID | Assumption | Used by |
|---|---|---|
| A-01 | {{…}} | {{BR-03, SC-02.4}} |

## 9. Not covered

| Source | Reason |
|---|---|
| {{S-7}} | {{e.g. marketing statement, no behaviour}} |

## 10. Implementation notes (optional, hints only)

- Retryable steps: {{…}}
- Operation events: {{…}}
- Permissions / tenancy: {{…}}
- Idempotency: {{…}}
