"""End to end through the CLI with the fake runner: every pause, rework, commit and abort."""

import subprocess
from pathlib import Path

import pytest

from sdlc_workflow.cli import main
from sdlc_workflow.graph import graph_document

JIRA = "ABC-42"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SDLC_RUNNER", "fake")
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "dev@example.com")
    git(tmp_path, "config", "user.name", "Dev")
    (tmp_path / "README.md").write_text("service\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def run(repo: Path, *args: str) -> int:
    return main(["--repo", str(repo), *args])


def pending(repo: Path) -> str:
    path = repo / ".workflow" / JIRA / "pending.md"
    return path.read_text() if path.exists() else ""


def test_full_flow(repo: Path) -> None:
    assert run(repo, "start", JIRA, "--requirement", "Book shipments for a shipper") == 0
    assert git(repo, "branch", "--show-current") == f"{JIRA}/book-shipments-for-a-shipper"
    assert "questions" in pending(repo) and "Q-01" in pending(repo)
    assert ".workflow/" in (repo / ".gitignore").read_text()

    # approving while questions are open is refused; partial answers are refused
    assert run(repo, "approve", JIRA) == 2
    assert run(repo, "answer", JIRA, "--set", "Q-01=Yes") == 2

    answers = repo / ".workflow" / JIRA / "answers.md"
    assert "Q-02: " in answers.read_text()
    answers.write_text("Q-01: Unique per tenant\nQ-02: 50\n")
    assert run(repo, "answer", JIRA, "--file", str(answers)) == 0
    assert "Requirement analysis — approval needed" in pending(repo)

    (repo / "documentation").mkdir()
    (repo / "documentation" / "summary.md").write_text("analysis\n")
    assert run(repo, "approve", JIRA, "--commit", "--note", "looks right") == 0
    message = git(repo, "log", "-1", "--format=%B")
    assert message.startswith(f"{JIRA}: Requirement analysis")
    assert "Co-Authored-By: Claude <noreply@anthropic.com>" in message
    assert ".workflow" not in git(repo, "show", "--name-only", "--format=", "HEAD")
    assert "Architecture design — approval needed" in pending(repo)

    assert run(repo, "rework", JIRA, "Split the HLD", "--to", "coding") == 2  # later phase
    assert run(repo, "rework", JIRA, "Split the HLD into two services") == 0
    assert "attempt 2" in pending(repo)
    assert run(repo, "approve", JIRA) == 0
    assert "Integration tests — approval needed" in pending(repo)
    assert run(repo, "approve", JIRA) == 0
    text = pending(repo)
    assert "Coding — approval needed" in text
    assert "coding/UC-01" in text and "coding/UC-02" in text
    assert run(repo, "approve", JIRA) == 0
    text = pending(repo)
    assert "Review and integration-test execution" in text
    assert "6 passed" in text

    # review → rework defaults to a coding fix run, which then returns to its own gate
    assert run(repo, "rework", JIRA, "F-01 add the missing tenant filter") == 0
    assert "coding/fix" in pending(repo)
    assert (
        "F-01 add the missing tenant filter"
        in (repo / ".workflow" / JIRA / "logs" / "coding-fix-1.log").read_text()
    )
    assert run(repo, "approve", JIRA) == 0
    assert run(repo, "approve", JIRA) == 0
    assert pending(repo) == ""
    summary = (repo / ".workflow" / JIRA / "summary.md").read_text()
    assert f"# {JIRA} — completed" in summary
    assert "rework → coding" in summary
    assert run(repo, "approve", JIRA) == 2  # nothing waiting any more


def test_abort_and_restart(repo: Path) -> None:
    assert run(repo, "start", JIRA, "--requirement", "Something") == 0
    assert run(repo, "start", JIRA, "--requirement", "Something") == 2  # run exists
    assert run(repo, "abort", JIRA, "wrong ticket") == 0
    assert "aborted" in (repo / ".workflow" / JIRA / "summary.md").read_text()
    assert run(repo, "start", JIRA, "--requirement", "Other", "--restart") == 0
    assert "questions" in pending(repo)


def test_rejects_bad_ticket(repo: Path) -> None:
    assert run(repo, "start", "abc-1", "--requirement", "x") == 2


def test_graph_diagram_is_current() -> None:
    committed = Path(__file__).parent.parent / "docs" / "graph.md"
    assert committed.read_text() == graph_document(), "regenerate: sdlc-workflow graph --output docs/graph.md"
