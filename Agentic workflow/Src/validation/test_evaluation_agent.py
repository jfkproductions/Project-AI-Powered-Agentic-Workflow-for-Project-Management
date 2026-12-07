"""Deterministic tests for EvaluationAgent scoring and backward compatibility.

Run against both the Phase 1 agent library and its required Phase 2 copy.
No live API calls are made.
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[1]
PHASE_1 = SRC / "starter" / "phase_1"
PHASE_2 = SRC / "starter" / "phase_2"
sys.path.insert(0, str(PHASE_1))

import workflow_agents.base_agents as agents  # noqa: E402


class FakeCompletions:
    """Return queued evaluator strings; record every call."""

    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.contents.pop(0) if self.contents else "VERDICT: YES\nSCORE: 9"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class FakeEmbeddings:
    def create(self, **kwargs):  # pragma: no cover - unused here
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0])])


class Worker:
    """Worker returning a queued response per call."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    def respond(self, prompt):
        self.prompts.append(prompt)
        return self.responses.pop(0) if self.responses else "fallback response"


def install_fake_client(completions):
    fake = SimpleNamespace(
        chat=SimpleNamespace(completions=completions),
        embeddings=FakeEmbeddings(),
    )
    agents.OpenAI = lambda **kwargs: fake
    return fake


def make_evaluator(worker, completions, max_interactions=3):
    install_fake_client(completions)
    return agents.EvaluationAgent(
        openai_api_key="test-key",
        persona="You are an evaluation agent.",
        evaluation_criteria="The answer must be correct and complete.",
        agent_to_evaluate=worker,
        max_interactions=max_interactions,
    )


def test_accepted_high_quality_response():
    """VERDICT YES with score >= 8 is accepted in a single iteration."""
    worker = Worker(["A complete, correct answer."])
    evaluation = (
        "VERDICT: YES\n"
        "SCORE: 9\n"
        "CRITERIA: correctness - correct; completeness - complete; clarity - clear"
    )
    result = make_evaluator(worker, FakeCompletions([evaluation])).evaluate("Do it.")
    assert result["iterations"] == 1
    assert result["final_response"] == "A complete, correct answer."
    assert result["evaluation"] == evaluation
    assert agents.evaluation_is_accepted(result["evaluation"]) is True


def test_rejected_low_score_response():
    """VERDICT YES with score < 8 is rejected even though verdict is YES."""
    worker = Worker(["A mediocre answer.", "A better answer."])
    low_score = "VERDICT: YES\nSCORE: 5\nCRITERIA: completeness - partial"
    # max_interactions=1 stops after one interaction; not accepted.
    result = make_evaluator(worker, FakeCompletions([low_score]), max_interactions=1).evaluate("Do it.")
    assert agents.evaluation_is_accepted(result["evaluation"]) is False
    assert result["evaluation"] == low_score
    assert result["iterations"] == 1
    # A later high-score retry would still be needed; with one interaction it stops.
    assert len(worker.prompts) == 1


def test_verdict_no_with_high_score_rejected():
    """VERDICT NO rejects even a high numeric score."""
    assert agents.evaluation_is_accepted("VERDICT: NO\nSCORE: 10\nCRITERIA: wrong") is False
    assert agents.evaluation_is_accepted("VERDICT: no\nscore: 10") is False


def test_score_threshold_boundaries():
    """Score must be at least 8; 8 and above accepted, below rejected."""
    assert agents.evaluation_is_accepted("VERDICT: YES\nSCORE: 8\nCRITERIA: ok") is True
    assert agents.evaluation_is_accepted("VERDICT: YES\nSCORE: 8/10\nCRITERIA: ok") is True
    assert agents.evaluation_is_accepted("VERDICT: YES\nSCORE: 10\nCRITERIA: ok") is True
    assert agents.evaluation_is_accepted("VERDICT: YES\nSCORE: 7.9\nCRITERIA: ok") is False
    assert agents.evaluation_is_accepted("VERDICT: YES\nSCORE: 0\nCRITERIA: ok") is False


def test_retry_and_correction_behavior():
    """A rejected first attempt is corrected and retried; second attempt accepted."""
    worker = Worker(["first weak answer", "corrected strong answer"])
    completions = FakeCompletions(
        [
            "VERDICT: NO\nSCORE: 4\nCRITERIA: structure - missing labels",
            "Add the required labels.",  # correction instructions
            "VERDICT: YES\nSCORE: 9\nCRITERIA: structure - correct",
        ]
    )
    result = make_evaluator(worker, completions, max_interactions=3).evaluate("Do it.")

    assert result["iterations"] == 2
    assert result["final_response"] == "corrected strong answer"
    assert len(worker.prompts) == 2
    # Correction instructions are fed back to the worker.
    assert "Add the required labels." in worker.prompts[1]
    assert "The original prompt was: Do it." in worker.prompts[1]
    assert "The response to that prompt was: first weak answer" in worker.prompts[1]
    # Correction call is a separate temperature-0 model call.
    assert all(call["temperature"] == 0 for call in completions.calls)
    assert all(call["model"] == "gpt-4.1-mini" for call in completions.calls)


def test_exact_result_key_compliance():
    """evaluate() returns exactly the three required keys."""
    result = make_evaluator(Worker(["ok"]), FakeCompletions(["VERDICT: YES\nSCORE: 9"])).evaluate("x")
    assert set(result) == {"final_response", "evaluation", "iterations"}
    assert isinstance(result["final_response"], str)
    assert isinstance(result["evaluation"], str)
    assert isinstance(result["iterations"], int)


def test_backward_compatible_simple_yes_no():
    """A mocked evaluator returning plain Yes/No still works (no score needed)."""
    # Simple Yes accepted.
    result_yes = make_evaluator(Worker(["answer"]), FakeCompletions(["Yes, it is correct."])).evaluate("x")
    assert result_yes["iterations"] == 1
    assert agents.evaluation_is_accepted(result_yes["evaluation"]) is True

    # Simple No rejected; one retry then accepted.
    worker = Worker(["bad", "good"])
    completions = FakeCompletions(["No, incorrect.", "fix it", "Yes, correct."])
    result_no = make_evaluator(worker, completions, max_interactions=3).evaluate("x")
    assert result_no["iterations"] == 2
    assert result_no["final_response"] == "good"

    # Markdown-prefixed yes still accepted (existing behavior).
    assert agents.evaluation_is_accepted("**Yes**, it is acceptable.") is True
    assert agents.evaluation_is_accepted("No, it is not.") is False


def test_evaluator_instructions_request_format():
    """Evaluator instructions request VERDICT, SCORE, and CRITERIA."""
    instructions = agents.EVALUATOR_INSTRUCTIONS
    assert "VERDICT: YES or NO" in instructions
    assert "SCORE: 0-10" in instructions
    assert "CRITERIA" in instructions
    assert "criterion-by-criterion" in instructions

    worker = Worker(["answer"])
    completions = FakeCompletions(["VERDICT: YES\nSCORE: 9"])
    make_evaluator(worker, completions).evaluate("prompt text")
    evaluator_call = completions.calls[0]
    user_content = evaluator_call["messages"][-1]["content"]
    assert "VERDICT: YES or NO" in user_content
    assert "SCORE: 0-10" in user_content
    assert "CRITERIA" in user_content
    assert "Meet this criteria" in user_content
    assert evaluator_call["temperature"] == 0


def test_role_specific_quality_criteria():
    """Role-specific quality criteria exist for all three specialists."""
    pm = agents.quality_criteria_for_role("Product Manager")
    tpm = agents.quality_criteria_for_role("Program Manager")
    dev = agents.quality_criteria_for_role("Development Engineer")

    assert "user-story structure" in pm or "user story" in pm
    assert "product-spec grounding" in pm
    assert "persona" in pm and "action" in pm and "value" in pm

    assert "Feature Name" in tpm or "feature structure" in tpm
    assert "grouping quality" in tpm
    assert "traceability" in tpm
    assert "product-spec grounding" in tpm

    assert "task structure" in dev or "Task ID" in dev
    assert "story traceability" in dev
    assert "acceptance criteria" in dev.lower()
    assert "dependencies" in dev.lower()
    assert "technical completeness" in dev

    # Unknown roles get a safe generic fallback.
    assert agents.quality_criteria_for_role("Nobody").strip() != ""


def test_worker_and_evaluator_errors_are_typed():
    """Worker and evaluator failures raise distinct, concise error types."""
    class BoomWorker:
        def respond(self, prompt):
            raise RuntimeError("worker exploded")

    install_fake_client(FakeCompletions([]))
    evaluator = agents.EvaluationAgent(
        "test-key", "persona", "criteria", BoomWorker(), 2
    )
    try:
        evaluator.evaluate("x")
    except agents.WorkerAgentError as exc:
        assert "worker exploded" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("WorkerAgentError not raised")

    class BoomCompletions:
        def create(self, **kwargs):
            raise RuntimeError("evaluator exploded")

    fake = SimpleNamespace(
        chat=SimpleNamespace(completions=BoomCompletions()),
        embeddings=FakeEmbeddings(),
    )
    agents.OpenAI = lambda **kwargs: fake
    evaluator2 = agents.EvaluationAgent(
        "test-key", "persona", "criteria", Worker(["ok"]), 2
    )
    try:
        evaluator2.evaluate("x")
    except agents.EvaluationError as exc:
        assert "evaluator exploded" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("EvaluationError not raised")


def test_phase1_and_phase2_libraries_identical():
    """The required duplicated Phase 1/Phase 2 agent libraries stay in sync."""
    phase1 = (PHASE_1 / "workflow_agents" / "base_agents.py").read_bytes()
    phase2 = (PHASE_2 / "workflow_agents" / "base_agents.py").read_bytes()
    assert phase1 == phase2


def test_min_acceptance_score_is_eight():
    assert agents.MIN_ACCEPTANCE_SCORE == 8.0


if __name__ == "__main__":
    test_accepted_high_quality_response()
    test_rejected_low_score_response()
    test_verdict_no_with_high_score_rejected()
    test_score_threshold_boundaries()
    test_retry_and_correction_behavior()
    test_exact_result_key_compliance()
    test_backward_compatible_simple_yes_no()
    test_evaluator_instructions_request_format()
    test_role_specific_quality_criteria()
    test_worker_and_evaluator_errors_are_typed()
    test_phase1_and_phase2_libraries_identical()
    test_min_acceptance_score_is_eight()
    print("All mocked EvaluationAgent scoring checks passed.")
