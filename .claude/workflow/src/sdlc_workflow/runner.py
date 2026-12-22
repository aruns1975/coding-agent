"""Agent runners: Claude (via the Claude Agent SDK) and a deterministic fake for dry runs and tests."""

import asyncio
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

import yaml

from .state import RESULT_SCHEMA, PhaseResult, WorkflowError


@dataclass(frozen=True)
class AgentTask:
    label: str  # shown in progress lines, e.g. "coding UC-02"
    agent: str  # name of a .claude/agents/<agent>.md file
    prompt: str
    log_path: Path


class AgentRunner(Protocol):
    def run(self, task: AgentTask) -> PhaseResult: ...


def say(message: str) -> None:
    sys.stdout.write(message + "\n")
    sys.stdout.flush()


@dataclass(frozen=True)
class AgentDefinition:
    name: str
    prompt: str
    tools: list[str]


def load_agent(repo: Path, name: str) -> AgentDefinition:
    path = repo / ".claude" / "agents" / f"{name}.md"
    if not path.is_file():
        raise WorkflowError(f"agent definition not found: {path}")
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---", 2)
    meta = yaml.safe_load(front)
    tools = [t.strip() for t in str(meta.get("tools", "")).split(",") if t.strip()]
    return AgentDefinition(name=name, prompt=body.strip(), tools=tools)


class ClaudeRunner:
    """Runs one agent session per task, with the agent's own system prompt and tool list.

    Settings come from the repository only (`setting_sources=["project"]`), so every developer
    gets the same behaviour; organisation-managed policy still applies.
    """

    def __init__(self, repo: Path) -> None:
        self._repo = repo
        self._model = os.environ.get("SDLC_MODEL") or None
        # unset: only the agent's own tools are usable, and they are pre-approved (allowed_tools)
        self._permission_mode = os.environ.get("SDLC_PERMISSION_MODE") or None
        max_turns = os.environ.get("SDLC_MAX_TURNS")
        self._max_turns = int(max_turns) if max_turns else None

    def run(self, task: AgentTask) -> PhaseResult:
        return asyncio.run(self._run(task))

    async def _run(self, task: AgentTask) -> PhaseResult:
        from claude_agent_sdk import (
            AssistantMessage,
            ClaudeAgentOptions,
            ResultMessage,
            TextBlock,
            ToolUseBlock,
            query,
        )

        agent = load_agent(self._repo, task.agent)
        options = ClaudeAgentOptions(
            cwd=str(self._repo),
            setting_sources=["project"],
            system_prompt={"type": "preset", "preset": "claude_code", "append": agent.prompt},
            tools=agent.tools,
            allowed_tools=agent.tools,
            permission_mode=cast(Any, self._permission_mode),
            model=self._model,
            max_turns=self._max_turns,
            output_format={"type": "json_schema", "schema": RESULT_SCHEMA},
        )
        say(f"[{task.label}] {agent.name} started (log: {task.log_path})")
        outcome: Any = None
        task.log_path.parent.mkdir(parents=True, exist_ok=True)
        with task.log_path.open("w", encoding="utf-8") as log:
            log.write(f"# {task.label} · agent {agent.name}\n\n## Prompt\n\n{task.prompt}\n\n")
            try:
                async for message in query(prompt=task.prompt, options=options):
                    if isinstance(message, AssistantMessage):
                        for block in message.content:
                            if isinstance(block, TextBlock):
                                log.write(block.text + "\n")
                            elif isinstance(block, ToolUseBlock):
                                target = _tool_target(block.input).replace(f"{self._repo}/", "")
                                log.write(f"→ {block.name} {target}\n")
                                say(f"[{task.label}] {block.name} {target}".rstrip())
                    elif isinstance(message, ResultMessage):
                        outcome = message
            except Exception as error:  # the SDK raises after an error result; keep what we got
                log.write(f"\n## Error\n\n{error}\n")
                if outcome is None:
                    raise WorkflowError(f"{task.label}: agent session failed: {error}") from error
            log.write(f"\n## Result\n\n{getattr(outcome, 'result', '')}\n")

        if outcome is None:
            raise WorkflowError(f"{task.label}: agent session ended without a result")
        cost = float(getattr(outcome, "total_cost_usd", 0) or 0)
        structured = getattr(outcome, "structured_output", None)
        if getattr(outcome, "is_error", False) or not isinstance(structured, dict):
            result: PhaseResult = {
                "status": "failed",
                "summary": f"Agent did not return a result ({getattr(outcome, 'subtype', '?')}). "
                f"See the log.",
                "artifacts": [],
            }
        else:
            result = PhaseResult(**structured)  # type: ignore[typeddict-item]  # schema-validated
        result["cost_usd"] = round(cost, 4)
        result["log"] = str(task.log_path)
        say(f"[{task.label}] {result['status']} · ${cost:.2f}")
        return result


def _tool_target(tool_input: dict[str, Any]) -> str:
    for key in ("file_path", "path", "pattern", "command", "skill"):
        value = tool_input.get(key)
        if value:
            text = str(value).splitlines()[0]
            return text if len(text) <= 100 else text[:97] + "..."
    return ""


class FakeRunner:
    """Deterministic stand-in for Claude (SDLC_RUNNER=fake): exercises the graph, gates and
    scripts without spending tokens. It writes only its log."""

    def run(self, task: AgentTask) -> PhaseResult:
        task.log_path.parent.mkdir(parents=True, exist_ok=True)
        task.log_path.write_text(f"# {task.label} (fake)\n\n{task.prompt}\n", encoding="utf-8")
        say(f"[{task.label}] {task.agent} (fake) completed")
        result = self._result(task)
        result["cost_usd"] = 0.0
        result["log"] = str(task.log_path)
        return result

    @staticmethod
    def _result(task: AgentTask) -> PhaseResult:
        if task.agent == "requirement_analyser":
            answered = "answered these open questions" in task.prompt
            questions = (
                []
                if answered
                else [
                    {
                        "id": "Q-01",
                        "question": "Fake: is the reference unique per tenant?",
                        "default": "Yes, unique per tenant",
                        "blocking": True,
                    },
                    {
                        "id": "Q-02",
                        "question": "Fake: maximum page size?",
                        "default": "100",
                        "blocking": False,
                    },
                ]
            )
            return {
                "status": "completed",
                "summary": "Fake analysis: 2 use cases, 6 scenarios.",
                "artifacts": [
                    "documentation/requirement/summary.md",
                    "documentation/requirement/details_requirement.md",
                ],
                "use_cases": ["UC-01", "UC-02"],
                "open_questions": questions,  # type: ignore[typeddict-item]
            }
        if task.agent == "reviewer":
            return {
                "status": "completed",
                "summary": "Fake review.",
                "verdict": "Approve",
                "artifacts": ["documentation/review/review_fake.md"],
                "findings": [],
            }
        if task.agent == "integration_tester" and "mode `run`" in task.prompt:
            return {
                "status": "completed",
                "summary": "Fake run.",
                "artifacts": [],
                "tests": {"passed": 6, "failed": 0, "skipped": 0},
            }
        return {"status": "completed", "summary": f"Fake {task.label}.", "artifacts": []}


def make_runner(repo: Path) -> AgentRunner:
    kind = os.environ.get("SDLC_RUNNER", "claude")
    if kind == "fake":
        return FakeRunner()
    if kind == "claude":
        return ClaudeRunner(repo)
    raise WorkflowError(f"unknown SDLC_RUNNER: {kind} (use claude or fake)")
