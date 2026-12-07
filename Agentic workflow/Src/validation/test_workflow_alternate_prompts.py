"""Mocked Phase 2 tests proving configurable workflow-prompt adaptability.

No live API calls are made. We prove at least two different prompt types:
- full plan (user stories + product features + engineering tasks)
- features-only
- stories-only
- stories-plus-tasks

We also verify the CLI option `--workflow-prompt`, dynamic step extraction,
and that missing sections produce clear warnings rather than crashes.
"""

from __future__ import annotations

import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

PHASE_2 = Path(__file__).resolve().parents[1] / "starter" / "phase_2"
sys.path.insert(0, str(PHASE_2))

import workflow_agents.base_agents as base_agents  # noqa: E402
import agentic_workflow  # noqa: E402

PM_STEP = "Define user stories for the Email Router."
PM_ROLE_DESC = (
    "Responsible for defining product personas and user stories "
    "only. Does not define features or tasks. Does not group stories."
)
TPM_STEP = "Define product features for the Email Router."
TPM_ROLE_DESC = (
    "Responsible for defining product features by grouping related "
    "user stories into cohesive groups. Does not define user stories "
    "or engineering tasks."
)
DEV_STEP = "Define engineering tasks for the Email Router."
DEV_ROLE_DESC = (
    "Responsible for defining detailed engineering tasks, acceptance "
    "criteria, effort estimates, and dependencies. Does not define "
    "user stories or product features."
)

STORY_OUTPUT = "As a support representative, I want to see email categories so that I can respond faster."
FEATURE_OUTPUT = (
    "Feature Name: Email Classification\nDescription: Classifies email.\n"
    "Key Functionality: Intent detection.\nUser Benefit: Faster triage."
)
TASK_OUTPUT = (
    "Task ID: T-001\nTask Title: Build classifier\nRelated User Story: Email categories\n"
    "Description: Build the classifier.\nAcceptance Criteria: It classifies email.\n"
    "Estimated Effort: 5 days\nDependencies: None"
)
EVAL_YES = "VERDICT: YES\nSCORE: 9\nCRITERIA: structure - correct; grounding - good"


def _vector_for(text, step_vector_map):
    if text in step_vector_map:
        return step_vector_map[text]
    if text == PM_ROLE_DESC:
        return [1.0, 0.0, 0.0]
    if text == TPM_ROLE_DESC:
        return [0.0, 1.0, 0.0]
    if text == DEV_ROLE_DESC:
        return [0.0, 0.0, 1.0]
    return [0.0, 0.0, 0.0]


class FakeCompletions:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.contents.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class FakeEmbeddings:
    def __init__(self, step_vector_map):
        self.step_vector_map = step_vector_map
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = kwargs["input"]
        return SimpleNamespace(data=[SimpleNamespace(embedding=_vector_for(text, self.step_vector_map))])


def _install(contents, step_vector_map):
    fake = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions(contents)),
        embeddings=FakeEmbeddings(step_vector_map),
    )
    base_agents.OpenAI = lambda **kwargs: fake
    return fake


def _build_and_run(workflow_prompt, contents, step_vector_map):
    fake = _install(contents, step_vector_map)
    agents = agentic_workflow.build_workflow_agents("test-key", "Email Router product specification.")
    output = io.StringIO()
    with redirect_stdout(output):
        records, failures = agentic_workflow.run_workflow(workflow_prompt, agents, ["test-key"])
        agentic_workflow.warn_if_missing_plan_sections(records)
        agentic_workflow.assemble_project_plan(records)
        agentic_workflow.print_failure_summary(failures)
    return fake, records, failures, output.getvalue()


def _section(text, start, end=None):
    start_idx = text.index(start)
    start_idx += len(start)
    end_idx = text.index(end, start_idx) if end else len(text)
    return text[start_idx:end_idx]


def test_cli_workflow_prompt_option():
    """--workflow-prompt is accepted; default preserves the three-stage plan."""
    args = agentic_workflow.parse_args(["--workflow-prompt", "Define only the key product features for the Email Router."])
    assert args.workflow_prompt == "Define only the key product features for the Email Router."
    default_args = agentic_workflow.parse_args([])
    assert default_args.workflow_prompt == agentic_workflow.DEFAULT_WORKFLOW_PROMPT
    assert "user stories" in default_args.workflow_prompt
    assert "product features" in default_args.workflow_prompt
    assert "engineering tasks" in default_args.workflow_prompt
    assert "three steps" in default_args.workflow_prompt


def test_full_plan_prompt():
    """Prompt type A: full plan produces stories, features, and engineering tasks."""
    step_vector_map = {PM_STEP: [1.0, 0.0, 0.0], TPM_STEP: [0.0, 1.0, 0.0], DEV_STEP: [0.0, 0.0, 1.0]}
    contents = [
        f"1. {PM_STEP}\n2. {TPM_STEP}\n3. {DEV_STEP}",  # planner
        STORY_OUTPUT, EVAL_YES,      # Product Manager
        FEATURE_OUTPUT, EVAL_YES,    # Program Manager
        TASK_OUTPUT, EVAL_YES,       # Development Engineer
    ]
    fake, records, failures, text = _build_and_run(
        "Produce a project plan with three steps only: 1. Define user stories. 2. Define product features. 3. Define engineering tasks.",
        contents,
        step_vector_map,
    )
    assert not failures
    assert len(fake.chat.completions.calls) == 7
    assert {r["role"] for r in records} == {
        "Product Manager", "Program Manager", "Development Engineer"
    }
    assert "--- User Stories ---" in text
    assert "--- Product Features ---" in text
    assert "--- Engineering Tasks ---" in text
    assert "As a support representative" in _section(text, "--- User Stories ---", "--- Product Features ---")
    assert "Feature Name: Email Classification" in _section(text, "--- Product Features ---", "--- Engineering Tasks ---")
    assert "Task ID: T-001" in _section(text, "--- Engineering Tasks ---", "*** Failure Summary ***")
    assert "No output was generated for this section." not in text


def test_features_only_prompt():
    """Prompt type B: features-only plan produces only Program Manager output."""
    step_vector_map = {TPM_STEP: [0.0, 1.0, 0.0]}
    contents = [
        TPM_STEP,                 # planner extracts only the features step
        FEATURE_OUTPUT, EVAL_YES,  # Program Manager only
    ]
    fake, records, failures, text = _build_and_run(
        "Define only the key product features for the Email Router.",
        contents,
        step_vector_map,
    )
    assert not failures
    assert len(fake.chat.completions.calls) == 3  # 1 planner + worker + evaluator
    assert [r["role"] for r in records] == ["Program Manager"]
    # Only requested specialist output is produced.
    assert "Feature Name: Email Classification" in text
    assert "As a support representative" not in text
    assert "Task ID: T-001" not in text
    # Missing sections warn clearly, do not crash.
    assert "No output was generated for this section." in _section(text, "--- User Stories ---", "--- Product Features ---")
    assert "No output was generated for this section." in _section(text, "--- Engineering Tasks ---", "*** Failure Summary ***")
    assert "Warning: the workflow did not produce output for these roles:" in text


def test_stories_only_prompt():
    """Prompt type C: user-stories-only plan produces only Product Manager output."""
    step_vector_map = {PM_STEP: [1.0, 0.0, 0.0]}
    contents = [PM_STEP, STORY_OUTPUT, EVAL_YES]
    fake, records, failures, text = _build_and_run(
        "Define user stories only for the Email Router.",
        contents,
        step_vector_map,
    )
    assert not failures
    assert len(fake.chat.completions.calls) == 3
    assert [r["role"] for r in records] == ["Product Manager"]
    assert "As a support representative" in _section(text, "--- User Stories ---", "--- Product Features ---")
    assert "Feature Name:" not in text
    assert "Task ID:" not in text


def test_stories_plus_tasks_prompt():
    """Prompt type D: stories-plus-tasks plan produces two specialists only."""
    step_vector_map = {PM_STEP: [1.0, 0.0, 0.0], DEV_STEP: [0.0, 0.0, 1.0]}
    contents = [
        f"1. {PM_STEP}\n2. {DEV_STEP}",  # planner extracts two steps
        STORY_OUTPUT, EVAL_YES,           # Product Manager
        TASK_OUTPUT, EVAL_YES,            # Development Engineer
    ]
    fake, records, failures, text = _build_and_run(
        "Define user stories and engineering tasks for the Email Router.",
        contents,
        step_vector_map,
    )
    assert not failures
    assert len(fake.chat.completions.calls) == 5  # 1 planner + 2*(worker+evaluator)
    assert [r["role"] for r in records] == ["Product Manager", "Development Engineer"]
    assert "As a support representative" in text
    assert "Task ID: T-001" in _section(text, "--- Engineering Tasks ---", "*** Failure Summary ***")
    # Program Manager not requested -> no feature output; clear warning only.
    assert "Feature Name:" not in text
    assert "No output was generated for this section." in _section(text, "--- Product Features ---", "--- Engineering Tasks ---")


def test_dynamic_step_extraction_respects_requested_steps():
    """The Action Planning Agent output drives which specialists run."""
    # Features-only request must NOT auto-add stories or tasks steps.
    step_vector_map = {TPM_STEP: [0.0, 1.0, 0.0]}
    contents = [TPM_STEP, FEATURE_OUTPUT, EVAL_YES]
    fake, records, failures, text = _build_and_run(
        "Define only the key product features for the Email Router.", contents, step_vector_map
    )
    routed_steps = [c for c in fake.chat.completions.calls]
    assert len(records) == 1
    assert records[0]["step"] == TPM_STEP


if __name__ == "__main__":
    test_cli_workflow_prompt_option()
    test_full_plan_prompt()
    test_features_only_prompt()
    test_stories_only_prompt()
    test_stories_plus_tasks_prompt()
    test_dynamic_step_extraction_respects_requested_steps()
    print("All mocked alternate-prompt checks passed.")
