"""The LangGraph workflow.

    setup → requirement → clarify ⇄ requirement → gate
          → architecture → clarify → gate
          → integration_tests → clarify → gate
          → coding (one run per use case, or one fix run) → clarify → gate
          → review → it_run → clarify → gate
          → finish

`clarify` pauses (interrupt) while the phase has unanswered questions and reruns the phase with
the answers. `gate` pauses for the human decision: approve (optionally commit) → next phase,
rework with feedback → that phase or an earlier one, abort → finish. Each pause is resumed by
the scripts in .claude/scripts/workflow/, possibly days later, from the SQLite checkpoint.
"""

import datetime as dt
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer, Command, interrupt

from . import prompts
from .gitops import RUN_DIR, Git
from .runner import AgentRunner, AgentTask, FakeRunner
from .state import (
    IT_RUN,
    PHASE_BY_NAME,
    PHASE_NAMES,
    Decision,
    PhaseResult,
    Question,
    WorkflowState,
    next_phase,
)


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def run_dir(state: WorkflowState) -> Path:
    return Path(state["repo"]) / RUN_DIR / state["jira"]


def phase_results(state: WorkflowState, phase: str) -> dict[str, PhaseResult]:
    """The results shown at a phase's gate: the phase itself plus its sub-runs."""
    results = state.get("results", {})
    if phase == "coding":
        return {k: v for k, v in results.items() if k.startswith("coding/")}
    if phase == "review":
        return {k: v for k, v in results.items() if k in ("review", "it_run")}
    return {k: v for k, v in results.items() if k == phase}


def unanswered(state: WorkflowState, phase: str) -> list[Question]:
    """Questions to put to the approver: all open ones for the requirement, blocking ones for
    the architecture. Later phases surface questions at the gate instead."""
    if phase not in ("requirement", "architecture"):
        return []
    answered = state.get("answers", {}).get(phase, {})
    questions = state.get("results", {}).get(phase, {}).get("open_questions", [])
    return [
        q
        for q in questions
        if q["id"] not in answered and (phase == "requirement" or q.get("blocking", False))
    ]


def build_graph(runner: AgentRunner, git: Git) -> StateGraph[WorkflowState]:
    def execute(state: WorkflowState, key: str, agent: str, prompt: str, label: str) -> PhaseResult:
        attempt = state.get("attempts", {}).get(key, 0) + 1
        log_name = key.replace("/", "-")
        task = AgentTask(
            label=label,
            agent=agent,
            prompt=prompt,
            log_path=run_dir(state) / "logs" / f"{log_name}-{attempt}.log",
        )
        result = runner.run(task)
        result["attempt"] = attempt
        result["log"] = str(task.log_path.relative_to(state["repo"]))
        return result

    def store(state: WorkflowState, key: str, result: PhaseResult, **extra: Any) -> dict[str, Any]:
        attempts = {**state.get("attempts", {}), key: result.get("attempt", 1)}
        return {"results": {**state.get("results", {}), key: result}, "attempts": attempts, **extra}

    def setup(state: WorkflowState) -> dict[str, Any]:
        branch = git.ensure_branch(state["jira"], state.get("slug", "develop"))
        git.ensure_ignored()
        return {
            "branch": branch,
            "results": {},
            "attempts": {},
            "feedback": {},
            "answers": {},
            "pending_ucs": [],
            "current_phase": PHASE_NAMES[0],
        }

    def generic_phase(phase: str) -> Any:
        def node(state: WorkflowState) -> dict[str, Any]:
            spec = PHASE_BY_NAME[phase]
            result = execute(state, phase, spec.agent, prompts.phase_prompt(phase, state), spec.title.lower())
            return store(state, phase, result, current_phase=phase)

        return node

    def coding(state: WorkflowState) -> dict[str, Any]:
        agent = PHASE_BY_NAME["coding"].agent
        pending = state.get("pending_ucs", [])
        if pending:
            uc = pending[0]
            result = execute(
                state, f"coding/{uc}", agent, prompts.coding_uc_prompt(state, uc), f"coding {uc}"
            )
            return store(state, f"coding/{uc}", result, current_phase="coding", pending_ucs=pending[1:])
        result = execute(state, "coding/fix", agent, prompts.coding_fix_prompt(state), "coding fix")
        return store(state, "coding/fix", result, current_phase="coding")

    def after_coding(state: WorkflowState) -> str:
        return "coding" if state.get("pending_ucs") else "clarify"

    def review(state: WorkflowState) -> dict[str, Any]:
        result = execute(
            state, "review", PHASE_BY_NAME["review"].agent, prompts.review_prompt(state), "review"
        )
        return store(state, "review", result, current_phase="review")

    def it_run(state: WorkflowState) -> dict[str, Any]:
        result = execute(state, "it_run", IT_RUN.agent, prompts.it_run_prompt(state), "integration-test run")
        return store(state, "it_run", result)

    def clarify(state: WorkflowState) -> Command[str]:
        phase = state["current_phase"]
        questions = unanswered(state, phase)
        if not questions:
            return Command(goto="gate")
        reply = interrupt(
            {
                "kind": "questions",
                "jira": state["jira"],
                "phase": phase,
                "title": PHASE_BY_NAME[phase].title,
                "questions": questions,
            }
        )
        decision: Decision = {
            "phase": phase,
            "kind": "answers",
            "by": reply.get("by", "?"),
            "at": _now(),
            "note": reply.get("note", ""),
        }
        if reply.get("action") == "abort":
            decision["kind"] = "abort"
            return Command(goto="finish", update={"outcome": "aborted", "decisions": [decision]})
        given: dict[str, str] = reply.get("answers", {})
        answers = dict(state.get("answers", {}).get(phase, {}))
        for q in questions:
            if q["id"] in given:
                answers[q["id"]] = given[q["id"]]
            elif reply.get("accept_defaults"):
                answers[q["id"]] = f"{q['default']} (suggested default accepted)"
        return Command(
            goto=phase,
            update={
                "answers": {**state.get("answers", {}), phase: answers},
                "decisions": [decision],
            },
        )

    def gate(state: WorkflowState) -> Command[str]:
        phase = state["current_phase"]
        results = phase_results(state, phase)
        reply = interrupt(
            {
                "kind": "approval",
                "jira": state["jira"],
                "phase": phase,
                "title": PHASE_BY_NAME[phase].title,
                "results": results,
                "next": next_phase(phase) or "finish",
            }
        )
        action = reply["action"]
        decision: Decision = {
            "phase": phase,
            "kind": action,
            "by": reply.get("by", "?"),
            "at": _now(),
            "note": reply.get("note", ""),
        }
        if action == "abort":
            return Command(goto="finish", update={"outcome": "aborted", "decisions": [decision]})

        if action == "approve":
            if reply.get("commit"):
                body = "\n".join(f"- {k}: {r.get('summary', '')}" for k, r in results.items())
                sha = git.commit(state["jira"], PHASE_BY_NAME[phase].title, body)
                if sha:
                    decision["commit"] = sha
            target = next_phase(phase)
            update: dict[str, Any] = {"decisions": [decision]}
            if target == "coding":
                ucs = state.get("results", {}).get("requirement", {}).get("use_cases", [])
                kept = {k: v for k, v in state.get("results", {}).items() if not k.startswith("coding/")}
                update |= {"pending_ucs": list(ucs) or ["UC-01"], "results": kept}
            return Command(goto=target or "finish", update=update)

        # rework: rerun the target phase (default: this one; from review: coding) with feedback
        target = reply.get("target") or ("coding" if phase == "review" else phase)
        decision["target"] = target
        feedback = dict(state.get("feedback", {}))
        feedback[target] = [*feedback.get(target, []), reply.get("feedback", "")]
        update = {"feedback": feedback, "decisions": [decision]}
        if target == "coding":
            update["pending_ucs"] = []  # a focused fix run, not a re-implementation
        return Command(goto=target, update=update)

    def finish(state: WorkflowState) -> dict[str, Any]:
        return {"outcome": state.get("outcome") or "completed"}

    graph = StateGraph(WorkflowState)
    graph.add_node("setup", setup)
    for phase in ("requirement", "architecture", "integration_tests"):
        graph.add_node(phase, generic_phase(phase))
        graph.add_edge(phase, "clarify")
    graph.add_node("coding", coding)
    graph.add_node("review", review)
    graph.add_node("it_run", it_run)
    graph.add_node("clarify", clarify, destinations=("gate", "finish", *PHASE_NAMES))
    graph.add_node("gate", gate, destinations=("finish", *PHASE_NAMES))
    graph.add_node("finish", finish)

    graph.add_edge(START, "setup")
    graph.add_edge("setup", PHASE_NAMES[0])
    graph.add_conditional_edges("coding", after_coding, ["coding", "clarify"])
    graph.add_edge("review", "it_run")
    graph.add_edge("it_run", "clarify")
    graph.add_edge("finish", END)
    return graph


def compile_graph(
    runner: AgentRunner, git: Git, checkpointer: Checkpointer
) -> CompiledStateGraph[WorkflowState, None, WorkflowState, WorkflowState]:
    return build_graph(runner, git).compile(checkpointer=checkpointer)


def graph_document() -> str:
    """Markdown with the Mermaid diagram LangGraph draws for the compiled graph (docs/graph.md)."""
    compiled = build_graph(FakeRunner(), Git(Path())).compile()
    return (
        "# Workflow graph\n\n"
        "Generated from the compiled LangGraph by `sdlc-workflow graph --output docs/graph.md`; "
        "do not edit by hand. Solid edges are fixed; dashed edges are routing decisions "
        "(`clarify` and `gate` return `Command(goto=...)`, `coding` loops once per use case).\n\n"
        f"```mermaid\n{compiled.get_graph().draw_mermaid().strip()}\n```\n"
    )
