"""Task prompts for each agent run. The skills hold the method; prompts only give context and scope."""

from .state import IT_RUN, PHASE_BY_NAME, PhaseSpec, WorkflowState

_RETURN = {
    "requirement": (
        "`status`, `summary` (5 lines or fewer), `artifacts` (paths written), `use_cases` "
        "(every UC ID in the analysis, e.g. UC-01), and `open_questions` that are still "
        "unresolved (id, question, suggested default, blocking)."
    ),
    "architecture": (
        "`status`, `summary`, `artifacts`, and `open_questions` that block implementation "
        "(id, question, suggested default, blocking)."
    ),
    "integration_tests": (
        "`status`, `summary` (features and scenarios written, dry-run and coverage results), "
        "`artifacts`, and `findings` for anything that could not be specified."
    ),
    "coding": (
        "`status` (`failed` if the quality gate is not green), `summary` (what was implemented and "
        "the gate result), `artifacts` (files created or changed), and `findings` for anything left "
        "undone or deviating from the design."
    ),
    "review": (
        "`status`, `summary`, `artifacts` (the review report path), `verdict` (Approve / Approve "
        "with comments / Request changes), and `findings` (one line per blocker and major: "
        "ID, rule, location, problem)."
    ),
    "it_run": (
        "`status` (`failed` if any scenario failed or the suite could not run), `summary`, "
        "`artifacts` (report paths), `tests` (passed, failed, skipped scenario counts), and "
        "`findings` (one line per failed scenario: scenario, X-Request-Id, assertion)."
    ),
}


def _preamble(state: WorkflowState, spec: PhaseSpec) -> str:
    return (
        f"Jira ticket: {state['jira']}. Git branch: {state.get('branch', '?')}.\n"
        f"You are the `{spec.agent}` agent, running one phase of a gated delivery workflow. "
        f"Follow the `{spec.skill}` skill exactly: read `.claude/skills/{spec.skill}/SKILL.md` "
        "first and apply it.\n"
        "Rules for this run:\n"
        "- Nobody can answer questions during this run. Never stop to ask: record each question "
        "in `open_questions` with a suggested default, continue with that default as an "
        "explicit assumption, and say so in the summary.\n"
        "- Do not commit, create branches, or push. The workflow commits after human approval.\n"
    )


def _feedback(state: WorkflowState, phase: str) -> str:
    items = state.get("feedback", {}).get(phase, [])
    if not items:
        return ""
    lines = "\n".join(f"{n}. {text}" for n, text in enumerate(items, start=1))
    return (
        "\nThe approver sent this phase back for rework. Address every point (the last one is the "
        f"newest) and say in the summary how each was handled:\n{lines}\n"
    )


def _answers(state: WorkflowState, phase: str) -> str:
    answers = state.get("answers", {}).get(phase, {})
    if not answers:
        return ""
    lines = "\n".join(f"- {qid}: {answer}" for qid, answer in sorted(answers.items()))
    return (
        "\nThe approver answered these open questions. Record each answer in the documents "
        "(turn it into a rule or decision, mark the question resolved) and never return it in "
        f"`open_questions` again:\n{lines}\n"
    )


def _use_cases(state: WorkflowState) -> str:
    ucs = state.get("results", {}).get("requirement", {}).get("use_cases", [])
    return ",".join(ucs)


def phase_prompt(phase: str, state: WorkflowState) -> str:
    spec = PHASE_BY_NAME[phase]
    if phase == "requirement":
        body = (
            f"Analyse the requirement in `{state['requirement_path']}` (pass that path as the "
            "skill's argument). Update the existing documents if they already exist, keeping IDs "
            "stable.\n"
        )
    elif phase == "architecture":
        body = (
            "Design from `documentation/requirement/`. Update the existing design documents if they "
            "already exist.\n"
        )
    elif phase == "integration_tests":
        body = (
            "Run mode `init` if `integration-tests/` does not exist, then mode "
            f"`{_use_cases(state) or 'sync'}`. The service may not be implemented yet: do the dry "
            "run and the coverage check, and skip the real run.\n"
        )
    else:
        raise ValueError(f"no generic prompt for phase {phase}")
    return (
        _preamble(state, spec)
        + "\n"
        + body
        + _answers(state, phase)
        + _feedback(state, phase)
        + f"\nReturn structured output: {_RETURN[phase]}\n"
    )


def coding_uc_prompt(state: WorkflowState, uc: str) -> str:
    spec = PHASE_BY_NAME["coding"]
    return (
        _preamble(state, spec)
        + f"\nImplement {uc} from `documentation/design/low_level_design.md`. If the service has "
        "not been scaffolded yet (no `pom.xml` or `pyproject.toml`), run mode `scaffold` first, "
        f"then mode `{uc}`. The integration tests in `integration-tests/` specify the expected "
        "behaviour; do not edit them. Finish with a green quality gate.\n"
        + _feedback(state, "coding")
        + f"\nReturn structured output: {_RETURN['coding']}\n"
    )


def coding_fix_prompt(state: WorkflowState) -> str:
    spec = PHASE_BY_NAME["coding"]
    review = state.get("results", {}).get("review", {})
    report = ", ".join(review.get("artifacts", [])) or "none"
    return (
        _preamble(state, spec)
        + '\nRun mode `change "<the rework points below>"`: fix exactly the points listed, '
        f"nothing else. The latest review report is: {report}. Do not edit `integration-tests/`. "
        "Finish with a green quality gate.\n"
        + _feedback(state, "coding")
        + f"\nReturn structured output: {_RETURN['coding']}\n"
    )


def review_prompt(state: WorkflowState) -> str:
    spec = PHASE_BY_NAME["review"]
    return (
        _preamble(state, spec)
        + "\nReview the current branch against `main` plus uncommitted changes (the skill's "
        "default scope). Write the report, and run the quality gate if the toolchain is "
        "available. Never edit code.\n"
        + _feedback(state, "review")
        + f"\nReturn structured output: {_RETURN['review']}\n"
    )


def it_run_prompt(state: WorkflowState) -> str:
    return (
        _preamble(state, IT_RUN)
        + "\nRun mode `run` locally: start the infrastructure and the application with "
        "`scripts/infra/start.sh` and `scripts/app/start.sh` if they are not running, run "
        "`integration-tests/run.sh`, and stop only what you started. Never change a test to make "
        "it pass; a failing scenario is a finding.\n" + f"\nReturn structured output: {_RETURN['it_run']}\n"
    )
