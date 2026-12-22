---
name: architecture-design
description: Produces and maintains the architecture design from the requirement analysis (documentation/requirement/*). Writes documentation/design/ — high_level_design.md, low_level_design.md, interfaces.md (every system the application interacts with), entities.md and entity_relationship.md — traced to use-case/scenario/rule IDs and aligned with the engineering standards in .claude/references.
when_to_use: After requirement-analysis has produced documentation/requirement/details_requirement.md, when asked for HLD/LLD, interface specs, entity or ER design, or when the requirement analysis changed and the design must be updated.
argument-hint: "[java25|python] (optional; detected from the repo otherwise)"
allowed-tools: Read Write Edit Glob Grep
---

# Architecture Design

Turns the requirement analysis into a design that a developer (or developer agent) can implement
without guessing. Inputs and outputs are files:

| Input (read-only) | Output (`documentation/design/`) | Template |
|---|---|---|
| `documentation/requirement/details_requirement.md` | `high_level_design.md` | [templates/high_level_design.md](templates/high_level_design.md) |
| `documentation/requirement/summary.md` | `low_level_design.md` | [templates/low_level_design.md](templates/low_level_design.md) |
| `documentation/requirement/source.md` (for traceability) | `interfaces.md` | [templates/interfaces.md](templates/interfaces.md) |
| existing `documentation/design/*` (update mode) | `entities.md` | [templates/entities.md](templates/entities.md) |
| `.claude/references/<lang>/INDEX.md` + docs it routes to | `entity_relationship.md` | [templates/entity_relationship.md](templates/entity_relationship.md) |

If `details_requirement.md` is missing, stop and say: "run requirement-analysis first". Never design
from a ticket directly.

## Step 0 — Stack and standards

1. **Language.** Use `$ARGUMENTS` if given. Otherwise `pom.xml` means `java25` and `pyproject.toml`
   means `python`. If there's no code yet and no argument, use `java25` and record that as
   assumption `DA-01`.
2. Read `.claude/references/<lang>/INDEX.md`, then **only** the docs below. The design must obey
   them, and the LLD must cite their rule IDs where a decision follows from a rule.

   | Design area | Java docs | Python docs |
   |---|---|---|
   | Packages, layering | project-structure | project-structure |
   | REST contract | rest-api, request-context-headers | fastapi-api, request-context-headers |
   | Errors, retryability | error-handling, retry | error-handling, retry |
   | Events | operation-events | operation-events |
   | Security, tenancy | authentication, security | authentication, security |
   | Persistence | persistence-jpa | persistence |
   | Outbound calls | http-clients | async-concurrency |
   | Deployment | container-image, ../common/helm-deployment | container-image, ../common/helm-deployment |

## Process

1. **Absorb the requirement.** Collect every `UC`, `SC`, `BR`, `Q` and `A` ID. **Blocking** open
   questions (`Q` marked "Blocks design: yes") are not answered by the design. Design around their
   suggested default, and list them again in the HLD's open questions with the impact if the
   default turns out wrong.
2. **HLD** (`high_level_design.md`):
   - System context: actors, our service, every external system.
   - Containers and components, and the responsibility of each.
   - Main data flows, deployment view, technology choices with the standard that mandates them.
   - Quality attributes (performance, availability, security, observability) with concrete targets
     taken from the requirement's non-functional sections.
   - Design decisions as `D-01…`, each with the options considered and why this one was chosen.
     Also risks and open questions.
3. **Interfaces** (`interfaces.md`): **every** boundary the application crosses, as `IF-01…`:
   - inbound REST APIs we expose,
   - outbound HTTP APIs we call,
   - messages produced and consumed,
   - database, cache, identity provider, secret store, telemetry, files and object storage.

   For each one: direction, protocol, owner, authentication, contract (endpoints, schemas or
   topics), context headers, errors with retryable classification (J-ERR-08), timeouts and retry
   policy, idempotency, volumes and SLA. Name the UCs that use it.
4. **Entities** (`entities.md`): one `E-01…` per persistent business object:
   - purpose, table or collection, every attribute with type, nullability and constraints,
     identifier strategy,
   - tenant column, audit columns, optimistic-lock version, indexes (with the query that needs
     each one),
   - lifecycle as a state machine if it has states, the invariants (the `BR` IDs it enforces), and
     the operations that create or change it.

   Value objects embedded in an entity are listed under it, not as separate entities.
5. **Entity relationships** (`entity_relationship.md`): a Mermaid `erDiagram` of all entities, plus
   a relationship table (`R-01…`) giving cardinality, owning side, FK column, fetch strategy (LAZY
   by default, J-JPA-08), cascade and delete behaviour, and the business rule behind each
   relationship. Must agree with `entities.md` exactly.
6. **LLD** (`low_level_design.md`): per use case, the implementation blueprint:
   - Package/module and class list per layer (api / service / domain / persistence / client).
   - Endpoint contract: method, path, request/response records, status codes, `ErrorType` per
     failure.
   - A Mermaid `sequenceDiagram` of the main flow, showing transaction boundaries, retryable steps
     (`@Retryable` step beans) and `@PublishOutcome` events (`<Entity><Action>` prefixes,
     `@EventKey`s).
   - Authorisation (`@PreAuthorize` roles/scopes) and tenant scoping.
   - Validation rules mapped to `BR`s, and idempotency handling.
   - New configuration properties (`@ConfigurationProperties` record fields → env vars) and new
     secrets. These feed the `packaging` skill.
   - Observability: domain IDs logged, metrics.
   - The test plan: which `SC` becomes which unit, slice or integration test.
7. **Cross-check** (below), then write all five files.

## Rules

- **Traceability.** Every component, interface, entity, relationship and LLD section names the
  `UC`/`SC`/`BR` IDs it serves. Every `UC` and `SC` appears somewhere in the LLD. Anything with no
  requirement behind it is cut, or justified as a `D-xx` decision.
- **Standards first.** Never design against a standard: no new exception class per case, no
  `@Value`, no retry on a business method, no context passed by hand. If the requirement seems to
  need a deviation, record it as a decision with the rule ID and mark it "needs approval".
- **Stable IDs.** In update mode, keep the existing `D`, `IF`, `E`, `R` and `DA` IDs. Mark changed
  items `(changed)` and removed ones `(removed)`, and add a line to each file's **Change log** with
  the date and the requirement IDs that caused the change.
- **Entities ⇄ ER always together.** Any change to an entity's identity, a reference or a
  cardinality updates both `entities.md` and `entity_relationship.md` in the same run.
- **Diagrams are Mermaid,** so they render in Git hosting and IDEs. Keep each under about 25 nodes
  and split by use case if it's bigger.
- **Design, don't code.** Class and method names, signatures and records are fine. Method bodies
  are not.
- **Assumptions** made by the design are `DA-01…`. Never silently resolve a requirement ambiguity.

## Cross-check (all must hold before writing)

- [ ] Every UC has an LLD section, and every SC maps to a test in the LLD test plan.
- [ ] Every external system in the HLD context diagram has an `IF` entry, and the other way round.
- [ ] Every entity in `entities.md` is in the `erDiagram`, and every relationship in the table is in
      the diagram, with the same cardinality.
- [ ] Every outbound interface states its retryable failures and retry policy. Every write states
      its idempotency.
- [ ] Every tenant-owned entity has a tenant column, and every query in the LLD filters by it (J-SEC-04).
- [ ] Every new property or secret in the LLD is listed in its "Configuration & secrets" table.
- [ ] Blocking requirement questions are carried into the HLD open questions with their impact.

## Finish

Report in six lines or fewer:
- the files written or updated,
- counts: components, interfaces, entities, relationships, decisions,
- the decisions that need approval,
- the open questions that block implementation.
