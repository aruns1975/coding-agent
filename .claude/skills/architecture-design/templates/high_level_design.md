# {{Service name}} — High-Level Design

| | |
|---|---|
| Requirement | `documentation/requirement/details_requirement.md` ({{UC count}} use cases) |
| Stack | {{Java 25 / Spring Boot 4 · or · Python 3.13 / FastAPI}} — standards in `.claude/references/{{lang}}` |
| Status | Draft / Reviewed |

## 1. Purpose and scope

{{What the service does, for whom, and what it deliberately does not do (with UC/BR references).}}

## 2. System context

```mermaid
flowchart LR
    user([{{Actor}}]) -->|HTTPS + JWT| svc[{{service-name}}]
    svc -->|SQL| db[(PostgreSQL)]
    svc -->|HTTP| ext1[{{Downstream system}}]
    svc -->|publish| kafka[[{{topic}}]]
    idp[{{Identity provider}}] -.->|JWKS| svc
```

| External system | Role | Interface |
|---|---|---|
| {{Identity provider}} | issues/verifies JWTs | IF-0x |

## 3. Components

```mermaid
flowchart TB
    subgraph svc[{{service-name}}]
      api[API layer] --> service[Service layer] --> domain[Domain]
      service --> steps[Retryable steps] --> persistence[(Persistence)]
      steps --> clients[Outbound clients]
      service -. "@PublishOutcome" .-> events[Operation events → listeners]
    end
```

| Component | Responsibility | Serves | Standard |
|---|---|---|---|
| {{Feature}} API | {{REST endpoints for …}} | UC-01, UC-02 | J-API-* |

## 4. Key flows

| Flow | Use case | Summary | Detailed in |
|---|---|---|---|
| {{Transfer funds}} | UC-01 | {{validate → post ledger (1 tx, retryable) → notify (retryable)}} | LLD §UC-01 |

## 5. Data

{{Main entities and ownership in two or three sentences.}} Details: `entities.md`, `entity_relationship.md`.

## 6. Deployment view

| Aspect | Choice | Standard |
|---|---|---|
| Image | distroless, non-root | J-IMG / PY-IMG |
| Runtime | {{clouds × envs}}, Argo Rollouts blue-green | C-HELM, C-ARGO |
| Scaling | {{replicas, autoscaling trigger}} | C-HELM-10 |

## 7. Quality attributes

| Attribute | Target | How the design meets it | Source |
|---|---|---|---|
| Latency | {{p95 < 300 ms for UC-01}} | {{…}} | {{NFR / BR}} |
| Availability | {{…}} | {{…}} | |
| Security & tenancy | {{…}} | JWT, `@PreAuthorize`, tenant filter | J-AUTH, J-SEC-04 |
| Observability | {{…}} | log fields, metrics, outcome events | J-OBS |

## 8. Design decisions

| ID | Decision | Options considered | Rationale | Serves | Needs approval |
|---|---|---|---|---|---|
| D-01 | {{…}} | {{A / B}} | {{…}} | {{UC-01, BR-03}} | no |

## 9. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| {{…}} | {{…}} | {{…}} |

## 10. Assumptions and open questions

| ID | Assumption / question | Impact if wrong | Origin |
|---|---|---|---|
| DA-01 | {{…}} | {{…}} | design |
| Q-01 | {{carried from requirement}} | {{…}} | requirement (blocking) |

## Change log

| Date | Change | Caused by |
|---|---|---|
| {{YYYY-MM-DD}} | Initial design | {{UC-01…UC-0n}} |
