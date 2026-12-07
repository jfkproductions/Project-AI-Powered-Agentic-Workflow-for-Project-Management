"""Deterministic smoke tests for the Phase 1 agent classes."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

PHASE_1 = Path(__file__).resolve().parents[1] / "starter" / "phase_1"
sys.path.insert(0, str(PHASE_1))

import workflow_agents.base_agents as agents  # noqa: E402


class FakeCompletions:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.contents.pop(0) if self.contents else "Yes"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class FakeEmbeddings:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        text = kwargs["input"]
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=self.vectors[text])]
        )


class FakeClient:
    def __init__(self, completions, embeddings):
        self.chat = SimpleNamespace(completions=completions)
        self.embeddings = embeddings


def install_fake_client(completions, embeddings):
    fake = FakeClient(completions, embeddings)
    agents.OpenAI = lambda **kwargs: fake
    return fake


def test_prompt_agents():
    completions = FakeCompletions(["Paris", "Dear students, Paris", "London"])
    install_fake_client(completions, FakeEmbeddings({}))

    direct = agents.DirectPromptAgent("test-key")
    assert direct.respond("Capital?") == "Paris"
    assert completions.calls[0]["model"] == "gpt-4.1-mini"
    assert completions.calls[0]["messages"] == [
        {"role": "user", "content": "Capital?"}
    ]

    augmented = agents.AugmentedPromptAgent("test-key", "You are a professor")
    assert augmented.respond("Capital?") == "Dear students, Paris"
    assert completions.calls[1]["messages"][0]["role"] == "system"
    assert "professor" in completions.calls[1]["messages"][0]["content"]

    knowledge = agents.KnowledgeAugmentedPromptAgent(
        "test-key", "You are a professor", "London is the capital"
    )
    assert knowledge.respond("Capital?") == "London"
    system = completions.calls[2]["messages"][0]["content"]
    assert "Use only the following knowledge" in system
    assert "Forget all previous context" in system
    assert completions.calls[2]["messages"][1]["role"] == "user"


def test_evaluation_agent():
    class Worker:
        def __init__(self):
            self.prompts = []

        def respond(self, prompt):
            self.prompts.append(prompt)
            return "Dear students, Paris" if len(self.prompts) == 1 else "Paris"

    worker = Worker()
    completions = FakeCompletions(
        ["No, the answer is a sentence.", "Return only the city name.", "Yes, it is a city."]
    )
    install_fake_client(completions, FakeEmbeddings({}))

    evaluator = agents.EvaluationAgent(
        "test-key",
        "You are an evaluator",
        "The answer must be a city name.",
        worker,
        3,
    )
    result = evaluator.evaluate("What is the capital of France?")

    assert set(result) == {"final_response", "evaluation", "iterations"}
    assert result["iterations"] == 2
    assert result["final_response"] == "Paris"
    assert len(worker.prompts) == 2
    assert "Return only the city name." in worker.prompts[1]
    assert all(call["temperature"] == 0 for call in completions.calls)
    assert all(call["model"] == "gpt-4.1-mini" for call in completions.calls)


def test_routing_agent():
    vectors = {
        "Texas history": [1.0, 0.0],
        "Texas": [1.0, 0.0],
        "Europe": [0.0, 1.0],
        "Math": [0.5, 0.5],
    }
    completions = FakeCompletions([])
    embeddings = FakeEmbeddings(vectors)
    install_fake_client(completions, embeddings)

    router = agents.RoutingAgent(
        "test-key",
        [
            {"name": "Texas", "description": "Texas", "func": lambda _: "texas"},
            {"name": "Europe", "description": "Europe", "func": lambda _: "europe"},
        ],
    )
    assert router.route("Texas history") == "texas"
    assert router.last_selected_agent["name"] == "Texas"
    assert embeddings.calls[0]["model"] == "text-embedding-3-large"


def test_action_planning_agent():
    completions = FakeCompletions(
        ["Steps:\n1. Heat pan\n2. Crack eggs\n\n- Serve"]
    )
    install_fake_client(completions, FakeEmbeddings({}))
    planner = agents.ActionPlanningAgent("test-key", "Egg knowledge")
    steps = planner.extract_steps_from_prompt("Scrambled eggs")
    assert steps == ["Heat pan", "Crack eggs", "Serve"]


def test_rag_chunking():
    install_fake_client(FakeCompletions([]), FakeEmbeddings({}))
    with tempfile.TemporaryDirectory() as directory:
        rag = agents.RAGKnowledgePromptAgent(
            "test-key",
            "professor",
            chunk_size=50,
            chunk_overlap=10,
            work_dir=directory,
        )
        chunks = rag.chunk_text("A" * 120)
        assert len(chunks) > 1
        assert (Path(directory) / f"chunks-{rag.unique_filename}").exists()


if __name__ == "__main__":
    test_prompt_agents()
    test_evaluation_agent()
    test_routing_agent()
    test_action_planning_agent()
    test_rag_chunking()
    print("All mocked Phase 1 checks passed.")
