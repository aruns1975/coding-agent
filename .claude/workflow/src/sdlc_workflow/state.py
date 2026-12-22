"""Workflow state, phase catalogue and the structured result every agent run returns."""

import operator
import re
from dataclasses import dataclass
from typing import Annotated, Any, NotRequired, TypedDict

JIRA_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*-[0-9]+$")


class WorkflowError(Exception):
    """A user-facing error: wrong input, wrong state, or a git operation that cannot proceed."""


@dataclass(frozen=True)
class PhaseSpec:
    name: str
    title: str
    agent: str
    skill: str


# Order matters: approval of one phase starts the next.
PHASES: tuple[PhaseSpec, ...] = (
    PhaseSpec("requirement", "Requirement analysis", "requirement_analyser", "requirement-analysis"),
    PhaseSpec("architecture", "Architecture design", "architecture_designer", "architecture-design"),
    PhaseSpec("integration_tests", "Integration tests", "integration_tester", "integration-testing"),
    PhaseSpec("coding", "Coding", "developer", "implementation"),
    PhaseSpec("review", "Review and integration-test execution", "reviewer", "standards-review"),
)
PHASE_BY_NAME = {p.name: p for p in PHASES}
PHASE_NAMES = tuple(p.name for p in PHASES)
IT_RUN = PhaseSpec("it_run", "Integration-test execution", "integration_tester", "integration-testing")


def next_phase(phase: str) -> str | None:
    index = PHASE_NAMES.index(phase)
    return PHASE_NAMES[index + 1] if index + 1 < len(PHASE_NAMES) else None


class Question(TypedDict):
    id: str
    question: str
    default: str
    blocking: bool


class TestCounts(TypedDict, total=False):
    passed: int
    failed: int
    skipped: int


class PhaseResult(TypedDict, total=False):
    status: str  # completed | blocked | failed
    summary: str
    artifacts: list[str]
    open_questions: list[Question]
    use_cases: list[str]
    verdict: str
    findings: list[str]
    tests: TestCounts
    attempt: int
    cost_usd: float
    log: str


class Decision(TypedDict):
    phase: str
    kind: str  # answers | approve | rework | abort
    by: str
    at: str
    note: str
    target: NotRequired[str]
    commit: NotRequired[str]


class WorkflowState(TypedDict, total=False):
    jira: str
    repo: str
    requirement_path: str
    slug: str
    branch: str
    current_phase: str
    # results are keyed by phase, or "coding/UC-01", "coding/fix-2", "it_run" for sub-runs
    results: dict[str, PhaseResult]
    attempts: dict[str, int]
    feedback: dict[str, list[str]]
    answers: dict[str, dict[str, str]]
    pending_ucs: list[str]
    outcome: str  # completed | aborted
    decisions: Annotated[list[Decision], operator.add]


# JSON schema every agent run must return (Claude Agent SDK structured output).
RESULT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["completed", "blocked", "failed"]},
        "summary": {"type": "string"},
        "artifacts": {"type": "array", "items": {"type": "string"}},
        "open_questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "question": {"type": "string"},
                    "default": {"type": "string"},
                    "blocking": {"type": "boolean"},
                },
                "required": ["id", "question", "default", "blocking"],
            },
        },
        "use_cases": {"type": "array", "items": {"type": "string", "pattern": "^UC-[0-9]+$"}},
        "verdict": {"type": "string"},
        "findings": {"type": "array", "items": {"type": "string"}},
        "tests": {
            "type": "object",
            "properties": {
                "passed": {"type": "integer"},
                "failed": {"type": "integer"},
                "skipped": {"type": "integer"},
            },
        },
    },
    "required": ["status", "summary", "artifacts"],
}
