# sdlc-workflow — gated delivery workflow

A LangGraph workflow that takes a Jira ticket from requirement to reviewed, integration-tested
code. It drives the agents in `.claude/agents/` through the Claude Agent SDK, one phase at a time,
and **pauses for a human after every phase**. Pauses are resumed only through the scripts in
`.claude/scripts/workflow/`. In Claude Code, the `/develop` skill wraps the same scripts.

```
start.sh ─► setup (branch <JIRA>/<slug>, ignore .workflow/)
        ─► requirement ─► [questions ⇄ answer.sh] ─► [approval]
        ─► architecture ─► [blocking questions] ─► [approval]
        ─► integration_tests (init + features, dry run) ─► [approval]
        ─► coding (one developer run per UC) ─► [approval]
        ─► review ─► it_run (integration-tests/run.sh) ─► [approval] ─► finish

[approval]:  approve.sh [--commit]  → next phase
             rework.sh "feedback" [--to <phase>]  → rerun that phase with the feedback
             abort.sh "reason"  → finish (aborted)
```

The exact node graph, as LangGraph draws it from the compiled code, is in
[docs/graph.md](docs/graph.md). Regenerate it with `uv run sdlc-workflow graph --output docs/graph.md`
whenever the graph changes; a test fails if it is out of date. The repository
[README](../../README.md) has a phase-level diagram.

## Use

Run from inside the service repository. Requires `uv` and a logged-in Claude Code.

```bash
.claude/scripts/workflow/start.sh ABC-123 docs/requirement.md     # or "requirement text"
cat .workflow/ABC-123/pending.md                                  # what it waits for
.claude/scripts/workflow/answer.sh ABC-123 --file .workflow/ABC-123/answers.md
.claude/scripts/workflow/approve.sh ABC-123 --commit
.claude/scripts/workflow/rework.sh ABC-123 "UC-02 must reject duplicate references" --to requirement
.claude/scripts/workflow/status.sh [ABC-123]
.claude/scripts/workflow/resume.sh ABC-123                        # after an error or Ctrl-C
.claude/scripts/workflow/abort.sh ABC-123 "superseded by ABC-130"
```

Try the gates without spending tokens: `SDLC_RUNNER=fake .claude/scripts/workflow/start.sh …`.

## How it works

| Concern | Design |
|---|---|
| Pauses | LangGraph `interrupt()` in two nodes. `clarify` pauses while the phase has unanswered questions; `gate` pauses for the approval. Scripts resume with `Command(resume=…)`. |
| Durability | `SqliteSaver` at `.workflow/checkpoints.sqlite`, thread ID = Jira ID. A pause can last days, and a crash resumes from the last finished node. |
| Agent runs | `ClaudeRunner` starts one SDK session per task. It uses the agent file's body as the appended system prompt and its `tools` as the only tools (pre-approved), with project settings only. Each prompt names the skill to follow and returns a JSON-schema result (`state.RESULT_SCHEMA`). |
| Questions | Agents never wait for a human mid-run. They return `open_questions` with defaults, and the workflow asks them at the pause. The phase reruns with the answers, which the agent records as resolved. |
| Rework | Feedback is stored per phase and included in every later run of that phase. Rework to `coding` from the review gate is a single focused `change` run. Phases after the reworked one run again, each with its own gate. |
| Git | `setup` switches to `<JIRA>/<slug>`. `approve.sh --commit` commits as `<JIRA>: <phase title>` with the attribution trailer. Nothing is pushed. |
| Audit | `.workflow/<JIRA>/summary.md`: every decision (who, when, note, commit), every result, and the agent cost. Full transcripts are in `logs/`. |
| Concurrency | One command per ticket at a time (file lock). Different tickets run independently. |

Code: `state.py` (phases, state, result schema), `prompts.py`, `runner.py` (Claude and fake),
`graph.py`, `gitops.py`, `render.py`, `cli.py`.

## Develop

```bash
cd .claude/workflow
uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest
```

The tests drive the CLI end to end with the fake runner in a temporary git repo, covering
questions, rework, commit, review → coding fix, abort and restart.
