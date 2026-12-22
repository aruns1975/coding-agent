"""The few git operations the workflow performs: branch at start, commit after an approval."""

import os
import re
import subprocess
from pathlib import Path

from .state import WorkflowError

RUN_DIR = ".workflow"
_ATTRIBUTION = "Generated with Claude Code\n\nCo-Authored-By: Claude <noreply@anthropic.com>"


class Git:
    def __init__(self, repo: Path) -> None:
        self._repo = repo

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(["git", *args], cwd=self._repo, capture_output=True, text=True, check=False)
        if check and result.returncode != 0:
            raise WorkflowError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result

    def current_branch(self) -> str:
        return self._git("symbolic-ref", "--short", "HEAD").stdout.strip()

    def ensure_branch(self, jira: str, slug: str) -> str:
        """Stay on a branch that already carries the ticket; otherwise switch to <jira>/<slug>."""
        current = self.current_branch()
        if current.startswith(f"{jira}/") or current == jira:
            return current
        branch = f"{jira}/{slug}"
        exists = self._git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
        if exists.returncode == 0:
            self._git("checkout", branch)
        else:
            self._git("checkout", "-b", branch)
        return branch

    def ensure_ignored(self, pattern: str = f"{RUN_DIR}/") -> None:
        probe = self._git("check-ignore", "-q", f"{RUN_DIR}/probe", check=False)
        if probe.returncode == 0:
            return
        gitignore = self._repo / ".gitignore"
        existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
        separator = "" if not existing or existing.endswith("\n") else "\n"
        gitignore.write_text(
            f"{existing}{separator}# develop workflow run state (checkpoints, logs)\n{pattern}\n",
            encoding="utf-8",
        )

    def commit(self, jira: str, title: str, body: str) -> str | None:
        """Commit everything the phase changed (never the run state). Returns the short SHA, or
        None when there is nothing to commit."""
        self._git("add", "-A")  # RUN_DIR is git-ignored by setup
        if self._git("diff", "--cached", "--quiet", check=False).returncode == 0:
            return None
        message = f"{jira}: {title}\n\n{body.strip()}\n\n{_ATTRIBUTION}\n"
        self._commit(message)
        return self._git("rev-parse", "--short", "HEAD").stdout.strip()

    def _commit(self, message: str) -> None:
        result = subprocess.run(
            ["git", "commit", "-q", "-F", "-"],
            cwd=self._repo,
            input=message,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise WorkflowError(f"git commit failed: {result.stderr.strip()}")

    def user(self) -> str:
        email = self._git("config", "user.email", check=False).stdout.strip()
        return email or os.environ.get("USER", "unknown")


def slugify(text: str, max_words: int = 5) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())[:max_words]
    return "-".join(words)[:40].strip("-") or "develop"


def repo_root(start: Path) -> Path:
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=start,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise WorkflowError(f"{start} is not inside a git repository")
    return Path(result.stdout.strip())
