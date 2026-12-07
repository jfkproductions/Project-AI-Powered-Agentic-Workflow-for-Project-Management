"""Deterministic smoke test for the Phase 2 workflow."""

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
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = kwargs["input"]
        vectors = {
            "Define user stories for the Email Router.": [1.0, 0.0, 0.0],
            "Define product features for the Email Router.": [0.0, 1.0, 0.0],
            "Define engineering tasks for the Email Router.": [0.0, 0.0, 1.0],
            (
                "Responsible for defining product personas and user stories "
                "only. Does not define features or tasks. Does not group stories."
            ): [1.0, 0.0, 0.0],
            (
                "Responsible for defining product features by grouping related "
                "user stories into cohesive groups. Does not define user stories "
                "or engineering tasks."
            ): [0.0, 1.0, 0.0],
            (
                "Responsible for defining detailed engineering tasks, acceptance "
                "criteria, effort estimates, and dependencies. Does not define "
                "user stories or product features."
            ): [0.0, 0.0, 1.0],
        }
        return SimpleNamespace(data=[SimpleNamespace(embedding=vectors[text])])


def install_fake_client(contents):
    fake = SimpleNamespace(
        chat=SimpleNamespace(completions=FakeCompletions(contents)),
        embeddings=FakeEmbeddings(),
    )
    base_agents.OpenAI = lambda **kwargs: fake
    return fake


def main_test():
    contents = [
        (
            "1. Define user stories for the Email Router.\n"
            "2. Define product features for the Email Router.\n"
            "3. Define engineering tasks for the Email Router."
        ),
        "As a support representative, I want to see email categories so that I can respond faster.",
        "Yes, the story follows the required structure.",
        "Feature Name: Email Classification\nDescription: Classifies email.\nKey Functionality: Intent detection.\nUser Benefit: Faster triage.",
        "Yes, the feature follows the required structure.",
        "Task ID: T-001\nTask Title: Build classifier\nRelated User Story: Email categories\nDescription: Build the classifier.\nAcceptance Criteria: It classifies email.\nEstimated Effort: 5 days\nDependencies: None",
        "Yes, the task follows the required structure.",
    ]
    fake = install_fake_client(contents)

    agentic_workflow.load_api_key = lambda: "test-key"
    agentic_workflow.load_product_spec = lambda: "Email Router product specification."

    output = io.StringIO()
    with redirect_stdout(output):
        agentic_workflow.main()

    text = output.getvalue()
    assert "--- User Stories ---" in text
    assert "--- Product Features ---" in text
    assert "--- Engineering Tasks ---" in text
    assert "As a support representative" in text
    assert "Feature Name: Email Classification" in text
    assert "Task ID: T-001" in text
    assert len(fake.chat.completions.calls) == 7
    assert all(
        call["model"] == "gpt-4.1-mini"
        for call in fake.chat.completions.calls
    )
    print("All mocked Phase 2 workflow checks passed.")


if __name__ == "__main__":
    main_test()
