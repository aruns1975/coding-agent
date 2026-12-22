---
name: develop
description: Runs the gated delivery workflow (LangGraph, .claude/workflow) for a Jira ticket — requirement analysis with questions, architecture, integration tests, coding, then review plus integration-test execution — pausing for a human answer or approval after every phase. Accepts the Jira ID and the requirement as plain text or a file path.
when_to_use: When asked to develop, deliver or build a Jira ticket or requirement end to end; when asked to start, continue, approve, rework or check the status of a develop workflow run.
argument-hint: "<JIRA-ID> <requirement text | path to requirement file>"
allowed-tools: Bash Read Write
disable-model-invocation: true
---

# Develop — gated delivery workflow

The workflow engine is `.claude/workflow/` (LangGraph + Claude Agent SDK). It drives the agents
in this order and **pauses after each phase**. Every pause is resumed only by the scripts in
`.claude/scripts/workflow/`, so the user can also run them from their own terminal, possibly days
later.

| # | Phase | Agent | Pause |
|---|---|---|---|
| 1 | Requirement analysis | `requirement_analyser` | **questions** (open `Q-xx`, until all are answered), then **approval** |
| 2 | Architecture design | `architecture_designer` | questions (blocking only), then approval |
| 3 | Integration tests | `integration_tester` (init + features, dry run) | approval |
| 4 | Coding | `developer`, one run per use case | approval |
| 5 | Review + integration-test execution | `reviewer`, then `integration_tester run` | approval → done |

Run state, logs and the pending decision are in `<repo>/.workflow/<JIRA>/` (git-ignored):
- `pending.md`: what the run waits for,
- `answers.md`: the answer template,
- `summary.md`: the decisions and results,
- `logs/`.

## Start

1. **Parse `$ARGUMENTS`.** The first token is the Jira ID; the rest is the requirement.
   - The ID must match `[A-Z][A-Z0-9]*-[0-9]+`. If it is missing or invalid, ask for it. Never
     guess one.
   - If the rest is the path of an existing file, it is a file. Otherwise it is the text.
   - If the requirement is empty, ask for it.
2. **Check for an existing run:** `.claude/scripts/workflow/status.sh <JIRA>`.
   - If a run exists, show its pending decision and don't start another one.
   - Restart (`--restart`) only if the user explicitly asks to discard the run.
3. **Start in the background.** Phases take minutes:
   `.claude/scripts/workflow/start.sh <JIRA> <file | "text">`.
   - For text, write it to a scratch file first and pass the path, so that quoting can't change it.
   - The workflow switches to the branch `<JIRA>/<slug>`, unless the current branch already
     carries the ticket.
4. **When the script exits,** read `.workflow/<JIRA>/pending.md` and present it (see below).

## At every pause

The decision belongs to the user. You relay it; you never make it.

- **Questions.** Show each question with its suggested default.
  - Collect the user's answers, write them to `.workflow/<JIRA>/answers.md` (`Q-01: answer` per
    line), then run `answer.sh <JIRA> --file .workflow/<JIRA>/answers.md`.
  - Use `--accept-defaults` only if the user says to take the defaults.
  - Never answer a question yourself.
- **Approval.** Summarise the phase result in a few lines: status, artifacts, verdict, test counts
  and findings. Point to the documents to read.
  - Approve only when the user explicitly approves this phase in their own words. An earlier
    approval never covers a later phase.
  - When they approve, run `approve.sh <JIRA>`. Add `--commit` only if they ask for a commit; it
    commits as `<JIRA>: <phase title>` with the attribution trailer.
  - To send a phase back with the user's feedback, run `rework.sh <JIRA> "<feedback>" [--to <phase>]`.
    From the review gate, rework goes to `coding` by default, as one focused fix run.
  - To stop, run `abort.sh <JIRA> "<reason>"`. Nothing is reverted.
- **Errors.** When a script reports an error (agent failure, interruption), the run is
  checkpointed. Fix the cause, then run `resume.sh <JIRA>`. Don't restart.

Run `approve.sh`, `answer.sh`, `rework.sh` and `resume.sh` in the background, like `start.sh`.
They run the next phase before returning.

## Rules

- Never edit `.workflow/` by hand, except `answers.md`. Never delete `checkpoints.sqlite`.
- Never push or open a PR as part of this skill. After the run finishes, offer to, and follow the
  Jira policy for PRs.
- Report in five lines or fewer at each pause: the phase, its status, what it waits for, and the
  exact command options.

## Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `SDLC_RUNNER` | `claude` | `fake` runs the whole flow without Claude (to try the gates and scripts) |
| `SDLC_MODEL` | Claude Code default | model for the agent sessions |
| `SDLC_MAX_TURNS` | unlimited | turn cap per agent session |
| `SDLC_PERMISSION_MODE` | unset | unset: each agent can use only its own tools, all pre-approved |
