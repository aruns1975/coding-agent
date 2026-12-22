"""Markdown for the pending decision (`.workflow/<JIRA>/pending.md`) and the run summary."""

from typing import Any

from .state import Decision, PhaseResult

SCRIPTS = ".claude/scripts/workflow"


def _result_lines(key: str, result: PhaseResult) -> list[str]:
    lines = [
        f"### {key} — {result.get('status', '?')} (attempt {result.get('attempt', 1)}, "
        f"${result.get('cost_usd', 0):.2f})",
        "",
        result.get("summary", "").strip(),
        "",
    ]
    if result.get("verdict"):
        lines.append(f"**Verdict:** {result['verdict']}")
    tests = result.get("tests")
    if tests:
        lines.append(
            f"**Scenarios:** {tests.get('passed', 0)} passed · "
            f"{tests.get('failed', 0)} failed · {tests.get('skipped', 0)} skipped"
        )
    if result.get("artifacts"):
        lines.append("**Artifacts:** " + ", ".join(f"`{a}`" for a in result["artifacts"]))
    for finding in result.get("findings", []):
        lines.append(f"- {finding}")
    questions = result.get("open_questions", [])
    if questions:
        lines.append("**Open questions:**")
        lines += [
            f"- {q['id']}{' (blocking)' if q.get('blocking') else ''} {q['question']} — "
            f"*default:* {q['default']}"
            for q in questions
        ]
    if result.get("log"):
        lines.append(f"**Log:** `{result['log']}`")
    return [*lines, ""]


def render_pending(payload: dict[str, Any]) -> str:
    jira, title = payload["jira"], payload["title"]
    if payload["kind"] == "questions":
        lines = [
            f"# {jira} · {title} — questions",
            "",
            "The phase is paused until these are answered. The phase then reruns with the answers.",
            "",
        ]
        for q in payload["questions"]:
            blocking = " **(blocking)**" if q.get("blocking") else ""
            lines += [f"- **{q['id']}**{blocking} {q['question']}", f"  - suggested default: {q['default']}"]
        lines += [
            "",
            "## Answer",
            "",
            "```bash",
            f"{SCRIPTS}/answer.sh {jira} --file .workflow/{jira}/answers.md   "
            "# one 'Q-01: answer' per question",
            f'{SCRIPTS}/answer.sh {jira} --set "Q-01=..." --set "Q-02=..."',
            f"{SCRIPTS}/answer.sh {jira} --accept-defaults   # defaults for the rest",
            f'{SCRIPTS}/abort.sh {jira} "reason"',
            "```",
            "",
        ]
        return "\n".join(lines)

    lines = [f"# {jira} · {title} — approval needed", "", f"Approving starts: **{payload['next']}**.", ""]
    for key, result in payload["results"].items():
        lines += _result_lines(key, result)
    lines += [
        "## Decide",
        "",
        "```bash",
        f'{SCRIPTS}/approve.sh {jira} [--commit] [--note "..."]',
        f'{SCRIPTS}/rework.sh {jira} "what to change" [--to <phase>]',
        f'{SCRIPTS}/abort.sh {jira} "reason"',
        "```",
        "",
    ]
    return "\n".join(lines)


def answers_template(payload: dict[str, Any]) -> str:
    lines = ["# Answer each question after the colon. Lines starting with # are ignored.", ""]
    for q in payload["questions"]:
        lines += [f"# {q['question']}", f"# default: {q['default']}", f"{q['id']}: ", ""]
    return "\n".join(lines)


def render_summary(values: dict[str, Any]) -> str:
    decisions: list[Decision] = values.get("decisions", [])
    total = sum(r.get("cost_usd", 0) for r in values.get("results", {}).values())
    lines = [
        f"# {values['jira']} — {values.get('outcome', 'running')}",
        "",
        f"Branch `{values.get('branch', '?')}` · agent cost ${total:.2f}",
        "",
        "| When (UTC) | Phase | Decision | By | Commit | Note |",
        "|---|---|---|---|---|---|",
    ]
    for d in decisions:
        kind = d["kind"] + (f" → {d['target']}" if d.get("target") else "")
        lines.append(
            f"| {d['at']} | {d['phase']} | {kind} | {d['by']} | "
            f"{d.get('commit', '')} | {d['note'].replace('|', '/')} |"
        )
    lines.append("")
    for key, result in values.get("results", {}).items():
        lines += _result_lines(key, result)
    return "\n".join(lines)
