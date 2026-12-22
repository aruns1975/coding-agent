---
name: requirement-analysis
description: Analyse a requirement (Jira ticket text, pasted text, or a file) into use cases and scenarios, and write documentation/requirement/details_requirement.md (every use case explained with examples) and documentation/requirement/summary.md (scenarios as a numbered list with sub-lists).
when_to_use: When the user asks to analyse, break down, or document a requirement, feature request, user story, or ticket before design or coding starts.
argument-hint: "<path to requirement file | pasted requirement text>"
allowed-tools: Read Write Edit Glob Grep
---

# Requirement Analysis

Turn a raw requirement into two documents under `documentation/requirement/` (relative to the
repository root):

| File | Purpose | Reader |
|---|---|---|
| `details_requirement.md` | Every use case explained in detail, with flows, rules, examples and acceptance criteria | developers, testers, reviewers |
| `summary.md` | Every scenario as a numbered list with sub-lists, one line each | product owner, quick review, test planning |

Templates: [templates/details_requirement.md](templates/details_requirement.md) and
[templates/summary.md](templates/summary.md). Follow them exactly. Fill every section, and
write `None` when a section genuinely has nothing.

## Input

- `$ARGUMENTS` is either a file path (read it) or the requirement text itself.
- If nothing is given, look for an existing `documentation/requirement/source.md`. If that is missing
  too, stop and say that a requirement is needed. Never invent one.
- Save the original input verbatim in `documentation/requirement/source.md` the first time, so
  every statement in the analysis can be traced back to it.

## Process

1. **Read and quote.** Read the whole source. Note every sentence that states behaviour, a rule, a
   constraint or a number. These become the traceability references (`S-1`, `S-2`, … in source order).
2. **Find actors.** These are the people, roles and systems that start or take part in the behaviour.
   An external system is an actor.
3. **Find use cases.** One use case is one goal an actor achieves (e.g. "Transfer funds", "Update
   employee"). Name them `UC-01`, `UC-02`, … with a verb-noun title. Don't split one goal into
   several use cases just because its steps differ.
4. **Detail each use case.** Cover trigger, preconditions, main flow, alternate flows, business rules
   (`BR-01`…), data in and out, errors, and postconditions. Number the steps.
5. **Derive scenarios.** For every use case, cover each category below that applies. A scenario is
   one concrete path with a concrete outcome:
   - **Happy path:** the main flow succeeds.
   - **Alternate:** a valid variation (optional input present or absent, different actor or role).
   - **Validation:** missing, malformed or out-of-range input.
   - **Business rule violation:** e.g. insufficient balance, duplicate, wrong state.
   - **Authorisation and tenancy:** wrong role, another tenant's data, unauthenticated.
   - **Boundaries:** zero, maximum, empty list, exactly-at-limit dates and amounts.
   - **Concurrency and idempotency:** the same request twice, two updates at once.
   - **Dependency failure:** a database, downstream service or queue unavailable. Also say whether
     the failure is retryable or permanent.
6. **Write examples.** Every scenario in the details document gets a concrete example with real-looking
   values: input, state before, expected outcome, and state after. Use a table or a short JSON body.
   Never write "some value".
7. **Write acceptance criteria.** Give each use case Given/When/Then criteria, one per scenario.
   Each criterion must be checkable by a test.
8. **Record what is unknown.** Anything the source doesn't settle goes to **Open questions**
   (`Q-01`…), with why it matters and a suggested default. Anything you assumed to keep going goes
   to **Assumptions** (`A-01`…). Never present an assumption as a requirement.
9. **Write both files** from the templates. The summary is derived from the details. Write the
   details first, then the summary, so the two cannot drift.
10. **Self-check** before finishing (below).

## Rules

- **Trace everything.** Every business rule and scenario cites the source sentences (`S-n`) it comes
  from, or an assumption (`A-n`). A rule with neither does not belong in the document.
- **Keep IDs stable.** When updating existing documents, keep existing `UC`/`SC`/`BR`/`Q`/`A` IDs.
  Add new ones at the end of their list. Mark changed items `(changed)` and removed items
  `(removed)` instead of deleting them, so reviewers can see the difference.
- **Use scenario IDs** of the form `SC-<uc>.<n>` (`SC-01.3` = use case 1, scenario 3). Use the same
  ID in both files.
- **Write in plain language.** Use the domain's terms, defined once in the glossary. Avoid
  implementation words (class names, tables, endpoints) except in the optional "Implementation
  notes" section.
- **Don't design.** This is analysis. Implementation notes are hints for the developer agent, not
  decisions.
- **Keep the summary short.** One line per scenario, with its outcome after an arrow:
  `SC-01.2 Insufficient balance → transfer rejected, no balance changes`.

## Implementation notes (optional section in the details document)

If `.claude/references/<lang>/INDEX.md` exists, you may add hints that line up with the standards.
Only name concepts; don't load the full docs.
- Which steps look **retryable** (an external call, or one DB transaction) and which failures are
  permanent.
- Candidate **operation events** (`<Entity><Action>`, e.g. `FundTransfer`), and which IDs identify them.
- **Permissions** (roles/scopes) and **tenant** scoping implied by the requirement.
- **Idempotency** needs (e.g. a transfer ID generated once).

## Self-check (all must hold)

- [ ] Every source sentence `S-n` is used by at least one rule or scenario, or is listed under
      "Not covered" with a reason.
- [ ] Every use case has a happy path, at least one failure scenario, and acceptance criteria for
      each scenario.
- [ ] Every scenario in `summary.md` exists in `details_requirement.md` with the same ID and outcome,
      and the other way round.
- [ ] Every example uses concrete values.
- [ ] Open questions have a suggested default. Assumptions are marked as assumptions.
- [ ] No implementation detail appears outside "Implementation notes".

## Finish

Report back in five lines or fewer:
- the files written,
- the number of use cases and scenarios,
- the open questions that block design (by ID).
