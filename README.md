# Coding Agent

A Claude Code setup that takes a Jira ticket from requirement to reviewed, integration-tested code.
A person approves every step. Everything lives in `.claude/`:

- **Engineering standards** for Java 25 / Spring Boot 4 and Python 3.13 / FastAPI. These are
  small, rule-numbered documents that agents load only when they need them.
- **Agents and skills**, one per delivery step: requirement analysis, architecture, integration
  tests, coding with packaging, and review.
- **A gated workflow**, built with LangGraph and invoked by the `/develop` skill. It runs those
  agents in order and pauses for a human answer or approval after every phase.

Copy `.claude/` into a service repository. The agents then build and maintain the service
according to the standards.

---

## The develop workflow

```mermaid
flowchart TD
    start(["/develop ABC-123 &lt;requirement&gt;<br/>or start.sh"]) --> setup["setup<br/>branch ABC-123/&lt;slug&gt;"]
    setup --> req["1 · Requirement analysis<br/><i>requirement_analyser</i>"]
    req --> q{open<br/>questions?}
    q -- yes --> ask[/"⏸ questions<br/>answer.sh"/]
    ask --> req
    q -- no --> g1[/"⏸ approval"/]
    g1 -- approve.sh --> arch["2 · Architecture design<br/><i>architecture_designer</i>"]
    arch --> g2[/"⏸ approval<br/>(blocking questions first)"/]
    g2 -- approve.sh --> it["3 · Integration tests<br/><i>integration_tester</i><br/>features + dry run"]
    it --> g3[/"⏸ approval"/]
    g3 -- approve.sh --> code["4 · Coding<br/><i>developer</i><br/>one run per use case"]
    code --> g4[/"⏸ approval"/]
    g4 -- approve.sh --> rev["5 · Review<br/><i>reviewer</i>"]
    rev --> itrun["Integration-test run<br/><i>integration_tester</i>"]
    itrun --> g5[/"⏸ approval"/]
    g5 -- approve.sh --> done([finished])

    g1 & g2 & g3 & g4 -.->|"rework.sh + feedback"| redo(("rerun this or<br/>an earlier phase"))
    g5 -.->|"rework.sh → coding fix run"| code

    classDef pause fill:#fff4d6,stroke:#d9a400
    classDef agent fill:#e8f0ff,stroke:#4a6fd1
    class ask,g1,g2,g3,g4,g5 pause
    class req,arch,it,code,rev,itrun agent
```

With `rework.sh`, the phase you send it to (the current phase, or an earlier one with `--to`) runs again
with your feedback. At any pause, `abort.sh` stops the run (nothing is reverted). The phases after it then run again too, each with its own approval.

**How a run behaves**

- **Durable pauses.** State is checkpointed in SQLite (`.workflow/checkpoints.sqlite`, one thread
  per Jira ID). A pause can last days. After a crash or Ctrl-C, `resume.sh` continues from the last
  finished step.
- **Agents never wait for a person mid-run.** They return their open questions with suggested
  defaults, the workflow asks them at the pause, and the phase reruns with the answers.
- **Every decision is recorded.** `.workflow/<JIRA>/summary.md` holds who decided, when, the note,
  the commit and the agent cost. Full transcripts are in `.workflow/<JIRA>/logs/`.
- **Git.** The run works on `<JIRA>/<slug>`. `approve.sh --commit` commits the phase as
  `<JIRA>: <phase title>`. Nothing is pushed.

The exact node graph, generated from the code, is in
[.claude/workflow/docs/graph.md](.claude/workflow/docs/graph.md).

### Commands

Run these from the service repository root:

```bash
.claude/scripts/workflow/start.sh   ABC-123 docs/requirement.md   # or "requirement as text"
.claude/scripts/workflow/status.sh  [ABC-123]                     # what it waits for (also in .workflow/ABC-123/pending.md)
.claude/scripts/workflow/answer.sh  ABC-123 --file .workflow/ABC-123/answers.md   # or --set "Q-01=…", --accept-defaults
.claude/scripts/workflow/approve.sh ABC-123 [--commit] [--note "…"]
.claude/scripts/workflow/rework.sh  ABC-123 "what to change" [--to requirement|architecture|integration_tests|coding|review]
.claude/scripts/workflow/abort.sh   ABC-123 "reason"
.claude/scripts/workflow/resume.sh  ABC-123                       # after an error or Ctrl-C
```

In Claude Code, `/develop ABC-123 <text or file>` runs the same scripts. It shows you each pause,
and it answers or approves only when you tell it to.

To try the whole flow without spending tokens, set `SDLC_RUNNER=fake`. Other settings:
`SDLC_MODEL`, `SDLC_MAX_TURNS` and `SDLC_PERMISSION_MODE` (see the
[develop skill](.claude/skills/develop/SKILL.md)).

---

## Agents and skills

| Agent | Skills | Writes |
|---|---|---|
| `requirement_analyser` | `requirement-analysis` | `documentation/requirement/`: `source.md`, `details_requirement.md` (use cases, rules, examples, acceptance criteria) and `summary.md` (`SC-xx.y` scenarios, `Q-xx` open questions) |
| `architecture_designer` | `architecture-design` | `documentation/design/`: `high_level_design.md`, `low_level_design.md`, `interfaces.md`, `entities.md` and `entity_relationship.md` |
| `integration_tester` | `integration-testing` | `integration-tests/`: a standalone Cucumber JVM and Gherkin project, black-box over HTTP, one feature per use case and one scenario per `SC` |
| `developer` | `implementation`, `packaging` | `src/` and tests; `packaging/sql` (Liquibase); `packaging/docker` and `packaging/deployment` (Helm, Argo CD); `local/` (Docker Compose), `.env`, `.env_secret.example` and the `scripts/app` / `scripts/infra` scripts |
| `reviewer` | `standards-review` | `documentation/review/review_<date>_<branch>.md`: verified findings that cite rule IDs, with a verdict. It never edits code. |

`develop` is the only skill you invoke yourself. It orchestrates the others through the workflow.

## Engineering standards

All standards are in `.claude/references/`. Each is a short single-concept document with stable
rule IDs (`J-…` Java, `PY-…` Python, `C-…` common), ✅/❌ examples, a template and a review
checklist. Agents read the language `INDEX.md` first, then only the documents the task needs (see
[the loading protocol](.claude/references/README.md)).

| Area | Java 25 (`java25/`) | Python 3.13 (`python/`) |
|---|---|---|
| Language and style | language-features, code-style | language-features, code-style, type-safety |
| Structure and build | project-structure, maven-build | project-structure, packaging-tooling |
| API | rest-api, request-context-headers | fastapi-api, request-context-headers |
| Security | authentication, security | authentication, security |
| Errors and resilience | error-handling (one `ApplicationException` + `ErrorType`), retry (step level only) | error-handling (one `AppError`), retry |
| Events | operation-events, operation-events-infra | operation-events, operation-events-infra |
| Concurrency | concurrency, task-executor, context-propagation (`ScopedValue`) | async-concurrency, context-propagation |
| Data and integration | persistence-jpa, http-clients, configuration (no `@Value`) | persistence, configuration |
| Operations | observability, container-image (distroless, non-root), testing | observability, container-image, testing |

The common standards in `common/` apply to both languages:
- `database-schema`: Liquibase, admin/owner split, role grants.
- `helm-deployment`: layered values per cloud/env, Argo CD.
- `local-development`: Compose infra, `.env` / `.env_secret`, start/stop/status scripts.
- `integration-testing`: rules `C-IT-01…12`.

Copy-ready templates for each are in `common/templates/`.

---

## Repository layout

```
.claude/
├── agents/                 requirement_analyser, architecture_designer, integration_tester, developer, reviewer
├── skills/                 develop, requirement-analysis, architecture-design, integration-testing,
│                           implementation, packaging, standards-review (each with its templates)
├── references/             engineering standards: java25/, python/, common/ (+ templates)
├── workflow/               the LangGraph engine (Python, uv): src/sdlc_workflow, tests, docs/graph.md
└── scripts/workflow/       start, status, answer, approve, rework, abort, resume
```

The shape of a service repository built with it:

```
documentation/{requirement,design,review}/   src/ + tests      integration-tests/
packaging/{docker,deployment,sql}/           local/ .env .env_secret(.example, git-ignored secret)
scripts/{app,infra}/                         .workflow/   (run state, git-ignored)
```

## Getting started

**Prerequisites:**
- Claude Code, logged in.
- [`uv`](https://docs.astral.sh/uv/).
- Git.
- Docker, for the local infrastructure and the integration-test runs.
- JDK 25 and Maven, or Python 3.13, for the service itself.

1. Copy `.claude/` into the service repository and commit it.
2. Start a ticket: `/develop ABC-123 path/to/requirement.md` in Claude Code, or
   `.claude/scripts/workflow/start.sh ABC-123 path/to/requirement.md` in a terminal.
3. Answer the questions and approve each phase. Read the documents the pause points to before you
   approve.
4. When the run finishes, push the branch and open a PR (`ABC-123: <title>`, with a body starting
   `Ticket: ABC-123`).

You can also use the agents on their own without the workflow. For example, "use the reviewer
agent on this branch" or "/integration-testing run @smoke".

## Developing the workflow

```bash
cd .claude/workflow
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest
uv run sdlc-workflow graph --output docs/graph.md   # after changing the graph; a test checks it is current
```

More detail on the design (interrupts, checkpoints, runner, rework rules) is in
[.claude/workflow/README.md](.claude/workflow/README.md).

## Contributing

- Every branch, commit and PR carries a Jira ticket ID: branch `ABC-123/<desc>`, commit
  `ABC-123: <desc>`, and a PR body that starts with `Ticket: ABC-123`.
- Change a standard by following [.claude/references/README.md](.claude/references/README.md).
  Rule IDs are never renumbered; a rule that is no longer used is marked `(retired)`.
