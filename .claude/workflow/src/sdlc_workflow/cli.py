"""Command line used by .claude/scripts/workflow/*.sh. One run (LangGraph thread) per Jira ticket."""

import argparse
import fcntl
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from .gitops import RUN_DIR, Git, repo_root, slugify
from .graph import compile_graph, graph_document
from .render import answers_template, render_pending, render_summary
from .runner import make_runner, say
from .state import JIRA_PATTERN, PHASE_NAMES, WorkflowError


class Session:
    def __init__(self, repo: Path, jira: str, graph: Any) -> None:
        self.repo, self.jira, self.graph = repo, jira, graph
        self.config: Any = {"configurable": {"thread_id": jira}}
        self.dir = repo / RUN_DIR / jira

    def pending(self) -> dict[str, Any] | None:
        snapshot = self.graph.get_state(self.config)
        interrupts = [i for task in snapshot.tasks for i in task.interrupts]
        return interrupts[0].value if interrupts else None

    def values(self) -> dict[str, Any]:
        return dict(self.graph.get_state(self.config).values)

    def exists(self) -> bool:
        return bool(self.values())

    def advance(self, payload: Any) -> int:
        """Run the graph until the next pause or the end, then report where it stopped."""
        try:
            self.graph.invoke(payload, self.config)
        except WorkflowError:
            raise
        except Exception as error:  # boundary: keep the checkpoint, tell how to continue
            say(f"\n✗ {type(error).__name__}: {error}")
            say(
                f"The run is checkpointed. Fix the cause, then: .claude/scripts/workflow/resume.sh "
                f"{self.jira}"
            )
            return 1
        return self.report()

    def report(self) -> int:
        self.dir.mkdir(parents=True, exist_ok=True)
        pending_file = self.dir / "pending.md"
        values = self.values()
        (self.dir / "summary.md").write_text(render_summary(values), encoding="utf-8")
        payload = self.pending()
        if payload:
            text = render_pending(payload)
            pending_file.write_text(text, encoding="utf-8")
            if payload["kind"] == "questions":
                (self.dir / "answers.md").write_text(answers_template(payload), encoding="utf-8")
            say("\n" + text)
            say(f"(saved to {pending_file.relative_to(self.repo)})")
            return 0
        pending_file.unlink(missing_ok=True)
        if not self.graph.get_state(self.config).next:
            say(
                f"\n✓ {self.jira} finished: {values.get('outcome', '?')}. "
                f"Summary: {(self.dir / 'summary.md').relative_to(self.repo)}"
            )
            return 0
        say(
            f"\n{self.jira} stopped before {self.graph.get_state(self.config).next}; "
            f"run .claude/scripts/workflow/resume.sh {self.jira}"
        )
        return 1

    def require_pending(self, kind: str | None = None) -> dict[str, Any]:
        if not self.exists():
            raise WorkflowError(f"no run for {self.jira}; start one with start.sh")
        payload = self.pending()
        if payload is None:
            raise WorkflowError(f"{self.jira} is not waiting for a decision (see status.sh)")
        if kind and payload["kind"] != kind:
            hint = "answer.sh" if payload["kind"] == "questions" else "approve.sh / rework.sh"
            raise WorkflowError(f"{self.jira} is waiting for {payload['kind']}, use {hint}")
        return payload


@contextmanager
def open_session(repo: Path, jira: str) -> Iterator[Session]:
    if not JIRA_PATTERN.match(jira):
        raise WorkflowError(f"'{jira}' is not a Jira ticket ID (e.g. ABC-123)")
    (repo / RUN_DIR / jira).mkdir(parents=True, exist_ok=True)
    with (repo / RUN_DIR / jira / "run.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise WorkflowError(f"another workflow command is running for {jira}") from error
        db = repo / RUN_DIR / "checkpoints.sqlite"
        with SqliteSaver.from_conn_string(str(db)) as saver:
            graph = compile_graph(make_runner(repo), Git(repo), saver)
            yield Session(repo, jira, graph)


def cmd_start(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        if session.exists():
            if not args.restart:
                raise WorkflowError(
                    f"{args.jira} already has a run; use status.sh / resume.sh, "
                    "or start with --restart to discard it"
                )
            session.graph.checkpointer.delete_thread(args.jira)
        target = session.dir / "requirement.md"
        if args.requirement_file:
            source = Path(args.requirement_file).expanduser().resolve()
            if not source.is_file():
                raise WorkflowError(f"requirement file not found: {source}")
            shutil.copyfile(source, target)
        else:
            target.write_text(args.requirement.strip() + "\n", encoding="utf-8")
        text = target.read_text(encoding="utf-8")
        if not text.strip():
            raise WorkflowError("the requirement is empty")
        slug = args.slug or slugify(next((ln for ln in text.splitlines() if ln.strip()), ""))
        say(f"Starting {args.jira} (requirement: {target.relative_to(repo)})")
        return session.advance(
            {
                "jira": args.jira,
                "repo": str(repo),
                "slug": slugify(slug),
                "requirement_path": str(target.relative_to(repo)),
            }
        )


def cmd_status(args: argparse.Namespace, repo: Path) -> int:
    if args.jira:
        with open_session(repo, args.jira) as session:
            if not session.exists():
                raise WorkflowError(f"no run for {args.jira}")
            return session.report()
    runs = sorted(p.name for p in (repo / RUN_DIR).glob("*") if (p / "summary.md").is_file())
    if not runs:
        say("No workflow runs in this repository.")
    for jira in runs:
        pending = (repo / RUN_DIR / jira / "pending.md").is_file()
        say(f"{jira}: {'waiting for a decision' if pending else 'not waiting'} (.workflow/{jira}/summary.md)")
    return 0


def _parse_answers(path: Path) -> dict[str, str]:
    answers: dict[str, str] = {}
    current: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.lstrip().startswith("#"):
            continue
        head, sep, rest = line.partition(":")
        if sep and head.strip().startswith("Q-") and " " not in head.strip():
            current = head.strip()
            answers[current] = rest.strip()
        elif current and line.strip():
            answers[current] = f"{answers[current]}\n{line.strip()}".strip()
    return {k: v for k, v in answers.items() if v}


def cmd_answer(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        payload = session.require_pending("questions")
        answers: dict[str, str] = {}
        if args.file:
            answers |= _parse_answers(Path(args.file))
        for item in args.set or []:
            qid, sep, text = item.partition("=")
            if not sep or not text.strip():
                raise WorkflowError(f"--set expects Q-xx=answer, got '{item}'")
            answers[qid.strip()] = text.strip()
        ids = {q["id"] for q in payload["questions"]}
        unknown = sorted(set(answers) - ids)
        if unknown:
            raise WorkflowError(f"not an open question: {', '.join(unknown)}")
        missing = sorted(ids - set(answers))
        if missing and not args.accept_defaults:
            raise WorkflowError(
                f"unanswered: {', '.join(missing)} (answer them, or add "
                "--accept-defaults to take the suggested defaults)"
            )
        user = Git(repo).user()
        return session.advance(
            Command(
                resume={
                    "answers": answers,
                    "accept_defaults": args.accept_defaults,
                    "by": user,
                    "note": args.note or "",
                }
            )
        )


def cmd_approve(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        session.require_pending("approval")
        return session.advance(
            Command(
                resume={
                    "action": "approve",
                    "commit": args.commit,
                    "by": Git(repo).user(),
                    "note": args.note or "",
                }
            )
        )


def cmd_rework(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        payload = session.require_pending("approval")
        if args.to and PHASE_NAMES.index(args.to) > PHASE_NAMES.index(payload["phase"]):
            raise WorkflowError(f"cannot rework a later phase ({args.to}) from {payload['phase']}")
        return session.advance(
            Command(
                resume={
                    "action": "rework",
                    "target": args.to,
                    "feedback": args.feedback,
                    "by": Git(repo).user(),
                    "note": args.feedback,
                }
            )
        )


def cmd_abort(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        session.require_pending()
        return session.advance(
            Command(
                resume={
                    "action": "abort",
                    "by": Git(repo).user(),
                    "note": args.reason or "",
                }
            )
        )


def cmd_resume(args: argparse.Namespace, repo: Path) -> int:
    with open_session(repo, args.jira) as session:
        if not session.exists():
            raise WorkflowError(f"no run for {args.jira}")
        if session.pending():
            say(f"{args.jira} is waiting for a decision:")
            return session.report()
        if not session.graph.get_state(session.config).next:
            return session.report()
        return session.advance(None)


def cmd_graph(args: argparse.Namespace, repo: Path) -> int:
    document = graph_document()
    if args.output:
        Path(args.output).write_text(document, encoding="utf-8")
        say(f"wrote {args.output}")
    else:
        say(document)
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="sdlc-workflow", description=__doc__)
    root.add_argument("--repo", default=".", help="service repository (default: current dir)")
    sub = root.add_subparsers(required=True)

    start = sub.add_parser("start", help="start a run for a Jira ticket")
    start.add_argument("jira")
    source = start.add_mutually_exclusive_group(required=True)
    source.add_argument("--requirement-file")
    source.add_argument("--requirement", help="requirement as plain text")
    start.add_argument("--slug", help="branch description (default: from the requirement)")
    start.add_argument("--restart", action="store_true", help="discard an existing run")
    start.set_defaults(func=cmd_start)

    status = sub.add_parser("status", help="show the pending decision (or list runs)")
    status.add_argument("jira", nargs="?")
    status.set_defaults(func=cmd_status)

    answer = sub.add_parser("answer", help="answer the open questions")
    answer.add_argument("jira")
    answer.add_argument("--file", help="file with one 'Q-01: answer' per question")
    answer.add_argument("--set", action="append", metavar="Q-01=ANSWER")
    answer.add_argument("--accept-defaults", action="store_true")
    answer.add_argument("--note")
    answer.set_defaults(func=cmd_answer)

    approve = sub.add_parser("approve", help="approve the phase and start the next one")
    approve.add_argument("jira")
    approve.add_argument("--commit", action="store_true", help="commit the phase's changes")
    approve.add_argument("--note")
    approve.set_defaults(func=cmd_approve)

    rework = sub.add_parser("rework", help="send the phase (or an earlier one) back with feedback")
    rework.add_argument("jira")
    rework.add_argument("feedback")
    rework.add_argument("--to", choices=PHASE_NAMES)
    rework.set_defaults(func=cmd_rework)

    abort = sub.add_parser("abort", help="stop the run")
    abort.add_argument("jira")
    abort.add_argument("reason", nargs="?")
    abort.set_defaults(func=cmd_abort)

    resume = sub.add_parser("resume", help="continue a run that stopped on an error")
    resume.add_argument("jira")
    resume.set_defaults(func=cmd_resume)

    graph = sub.add_parser("graph", help="print the workflow graph as a Mermaid diagram")
    graph.add_argument("--output", help="write to this file instead of stdout")
    graph.set_defaults(func=cmd_graph)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        code: int = args.func(args, repo_root(Path(args.repo).resolve()))
    except WorkflowError as error:
        say(f"✗ {error}")
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
