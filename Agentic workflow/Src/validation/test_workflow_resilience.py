"""Deterministic negative-path tests for Phase 2 failure resilience.

Simulate router failures, evaluator failures, and worker failures. Verify
that recoverable step failures do not crash the workflow, no traceback is
emitted, a concise credential-free error is printed, other independent
steps still run, successful outputs are preserved, and a failure summary
is included in the final output. No live API calls are made.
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
TPM_STEP = "Define product features for the Email Router."
DEV_STEP = "Define engineering tasks for the Email Router."
FULL_PLAN = f"1. {PM_STEP}\n2. {TPM_STEP}\n3. {DEV_STEP}"

PM_ROLE = "Product Manager"
TPM_ROLE = "Program Manager"
DEV_ROLE = "Development Engineer"

PM_ROLE_DESC = (
    "Responsible for defining product personas and user stories "
    "only. Does not define features or tasks. Does not group stories."
)
TPM_ROLE_DESC = (
    "Responsible for defining product features by grouping related "
    "user stories into cohesive groups. Does not define user stories "
    "or engineering tasks."
)
DEV_ROLE_DESC = (
    "Responsible for defining detailed engineering tasks, acceptance "
    "criteria, effort estimates, and dependencies. Does not define "
    "user stories or product features."
)

STORY = "As a support representative, I want to see email categories so that I can respond faster."
FEATURE = (
    "Feature Name: Email Classification\nDescription: Classifies email.\n"
    "Key Functionality: Intent detection.\nUser Benefit: Faster triage."
)
TASK = (
    "Task ID: T-001\nTask Title: Build classifier\nRelated User Story: Email categories\n"
    "Description: Build the classifier.\nAcceptance Criteria: It classifies email.\n"
    "Estimated Effort: 5 days\nDependencies: None"
)
EVAL_YES = "VERDICT: YES\nSCORE: 9\nCRITERIA: ok"

STEP_VECTORS = {
    PM_STEP: [1.0, 0.0, 0.0],
    TPM_STEP: [0.0, 1.0, 0.0],
    DEV_STEP: [0.0, 0.0, 1.0],
    PM_ROLE_DESC: [1.0, 0.0, 0.0],
    TPM_ROLE_DESC: [0.0, 1.0, 0.0],
    DEV_ROLE_DESC: [0.0, 0.0, 1.0],
}


def _msg(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _detect_worker_role(system):
    # Match the persona prefix only; injected knowledge may mention role names.
    if system.startswith(f"You are a {TPM_ROLE}"):
        return TPM_ROLE
    if system.startswith(f"You are a {DEV_ROLE}"):
        return DEV_ROLE
    if system.startswith(f"You are a {PM_ROLE}"):
        return PM_ROLE
    return "Unknown"


class ResilienceCompletions:
    """Auto-generate planner/worker/evaluator outputs; inject failures."""

    def __init__(self, plan=FULL_PLAN, fail_eval_index=None, fail_worker_role=None):
        self.plan = plan
        self.fail_eval_index = fail_eval_index
        self.fail_worker_role = fail_worker_role
        self.eval_calls = 0
        self.worker_calls = 0
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        messages = kwargs["messages"]
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user = messages[-1]["content"]

        if "action planning agent" in system:
            return _msg(self.plan)
        if "VERDICT: YES or NO" in user:
            self.eval_calls += 1
            if self.fail_eval_index == self.eval_calls:
                raise RuntimeError("evaluator boom: transient evaluator failure")
            return _msg(EVAL_YES)
        if "evaluation assistant" in system:
            return _msg("correction instructions")
        self.worker_calls += 1
        role = _detect_worker_role(system)
        if self.fail_worker_role == role:
            raise RuntimeError("worker boom: specialist failure")
        output = {PM_ROLE: STORY, TPM_ROLE: FEATURE, DEV_ROLE: TASK}.get(role, "output")
        return _msg(output)


class FakeEmbeddings:
    def __init__(self, vectors, fail_on=None):
        self.vectors = vectors
        self.fail_on = fail_on
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = kwargs["input"]
        if self.fail_on is not None and text == self.fail_on:
            raise RuntimeError("routing boom: embedding backend unavailable")
        return SimpleNamespace(data=[SimpleNamespace(embedding=self.vectors.get(text, [0.0, 0.0, 0.0]))])


def _run_main(completions, embeddings):
    fake = SimpleNamespace(chat=SimpleNamespace(completions=completions), embeddings=embeddings)
    base_agents.OpenAI = lambda **kwargs: fake
    agentic_workflow.load_api_key = lambda: "test-key-not-printed"
    agentic_workflow.load_product_spec = lambda: "Email Router product specification."

    output = io.StringIO()
    error = None
    with redirect_stdout(output):
        try:
            agentic_workflow.main([])  # default workflow prompt
        except SystemExit as exc:  # clean exit codes are acceptable
            if exc.code not in (0, None):
                error = exc
        except Exception as exc:  # noqa: BLE001 - test asserts nothing escapes
            error = exc
    return output.getvalue(), error


def test_router_failure_is_recoverable():
    """A routing failure on one step does not crash; other steps still run."""
    completions = ResilienceCompletions()
    embeddings = FakeEmbeddings(STEP_VECTORS, fail_on=TPM_STEP)
    text, error = _run_main(completions, embeddings)

    assert error is None, f"workflow raised: {error!r}"
    assert "Traceback (most recent call last)" not in text
    assert "*** Consolidated Project Plan ***" in text
    assert "*** Failure Summary ***" in text
    # Concise error printed for the failed routing step.
    assert "routing boom" in text
    assert "stage=routing" in text
    assert TPM_STEP in text
    # Other independent steps ran and their outputs are preserved.
    assert STORY in text  # Product Manager
    assert TASK in text   # Development Engineer
    assert "Completed steps: 2" in text
    # No credential leakage.
    assert "test-key-not-printed" not in text


def test_evaluator_failure_is_recoverable():
    """An evaluator failure on one step does not crash; successful outputs kept."""
    completions = ResilienceCompletions(fail_eval_index=1)  # first evaluator call fails
    embeddings = FakeEmbeddings(STEP_VECTORS)
    text, error = _run_main(completions, embeddings)

    assert error is None, f"workflow raised: {error!r}"
    assert "Traceback (most recent call last)" not in text
    assert "*** Consolidated Project Plan ***" in text
    assert "*** Failure Summary ***" in text
    assert "stage=evaluation" in text
    assert "evaluator boom" in text
    # Failed Product Manager step recorded with its role.
    assert PM_ROLE in text
    # Other specialists still produce output.
    assert FEATURE in text  # Program Manager
    assert TASK in text     # Development Engineer
    assert "Completed steps: 2" in text
    assert "test-key-not-printed" not in text


def test_worker_failure_is_recoverable():
    """A worker failure on one step does not crash; successful outputs kept."""
    completions = ResilienceCompletions(fail_worker_role=PM_ROLE)
    embeddings = FakeEmbeddings(STEP_VECTORS)
    text, error = _run_main(completions, embeddings)

    assert error is None, f"workflow raised: {error!r}"
    assert "Traceback (most recent call last)" not in text
    assert "stage=worker" in text
    assert "worker boom" in text
    assert FEATURE in text
    assert TASK in text
    assert "Completed steps: 2" in text


def test_no_failure_summary_when_all_succeed():
    """A clean run reports no failed steps in the summary."""
    completions = ResilienceCompletions()
    embeddings = FakeEmbeddings(STEP_VECTORS)
    text, error = _run_main(completions, embeddings)
    assert error is None
    assert "Traceback (most recent call last)" not in text
    assert "No failed steps" in text
    assert "Completed steps: 3" in text


def test_process_workflow_step_isolated_router_raise():
    """_process_workflow_step catches a raising router and records the step."""
    class RaisingRouter:
        last_selected_agent = None

        def route(self, step):
            raise base_agents.RoutingError("routing boom")

    agents = agentic_workflow.build_workflow_agents("test-key", "spec")
    record, failure = agentic_workflow._process_workflow_step(
        1, "Define product features.", RaisingRouter(), agents, ["test-key"]
    )
    assert record is None
    assert failure is not None
    assert failure["stage"] == "routing"
    assert failure["step"] == "Define product features."
    assert "routing boom" in failure["error"]
    assert "test-key" not in failure["error"]


def test_sorry_string_fallback_recorded_as_routing_failure():
    """Router sorry-string fallback (no specialist) is recorded, not crashed."""
    class SorryRouter:
        last_selected_agent = None

        def route(self, step):
            return "Sorry, no suitable agent could be selected."

    agents = agentic_workflow.build_workflow_agents("test-key", "spec")
    record, failure = agentic_workflow._process_workflow_step(
        1, "Do something.", SorryRouter(), agents, []
    )
    assert record is None
    assert failure is not None
    assert failure["stage"] == "routing"


def test_secret_scrubbing():
    """Error text is scrubbed of credentials before output.

    Dummy token-like strings are assembled at runtime so no literal
    token pattern is stored in source; they are NOT real secrets.
    """
    fake_openai = "sk-" + "abcdef1234567890"
    fake_bearer = "Bearer sk-" + "zzzzzzzzzzzzzzzz"
    scrubbed = agentic_workflow.scrub_secrets(
        "failed with key " + fake_openai + " and " + fake_bearer + " and api_key=hunter2",
        secrets=["hunter2"],
    )
    assert fake_openai not in scrubbed
    assert ("sk-" + "zzzzzzzzzzzzzzzz") not in scrubbed
    assert "hunter2" not in scrubbed
    assert "[REDACTED]" in scrubbed
    msg = agentic_workflow.safe_error_message(RuntimeError("boom " + fake_openai), ["secret"])
    assert fake_openai not in msg


def test_logging_without_credentials():
    """Configuring logging does not emit credentials."""
    agentic_workflow.configure_logging()
    # safe_error_message output (what we log) never contains the key.
    assert "test-key" not in agentic_workflow.safe_error_message(
        RuntimeError("error test-key"), ["test-key"]
    )


if __name__ == "__main__":
    test_router_failure_is_recoverable()
    test_evaluator_failure_is_recoverable()
    test_worker_failure_is_recoverable()
    test_no_failure_summary_when_all_succeed()
    test_process_workflow_step_isolated_router_raise()
    test_sorry_string_fallback_recorded_as_routing_failure()
    test_secret_scrubbing()
    test_logging_without_credentials()
    print("All mocked failure-resilience checks passed.")
