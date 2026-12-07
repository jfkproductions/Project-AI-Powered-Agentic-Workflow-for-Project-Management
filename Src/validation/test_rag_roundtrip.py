"""Smoke test for the RAG embedding round trip."""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

PHASE_1 = Path(__file__).resolve().parents[1] / "starter" / "phase_1"
sys.path.insert(0, str(PHASE_1))

import workflow_agents.base_agents as agents  # noqa: E402


class FakeEmbeddings:
    def create(self, **kwargs):
        text = kwargs["input"]
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[1.0, 0.0] if "Crosscurrents" in text else [0.0, 1.0])]
        )


class FakeCompletions:
    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content="Dear students, Crosscurrents.")
                )
            ]
        )


class FakeClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=FakeCompletions())
        self.embeddings = FakeEmbeddings()


agents.OpenAI = lambda **kwargs: FakeClient()

with tempfile.TemporaryDirectory() as directory:
    rag = agents.RAGKnowledgePromptAgent(
        "test-key",
        "professor",
        chunk_size=1000,
        work_dir=directory,
    )
    rag.chunk_text("Clara hosts a podcast called Crosscurrents.")
    rag.calculate_embeddings()
    answer = rag.find_prompt_in_knowledge("What is the podcast?")
    assert "Crosscurrents" in answer
    print("RAG round-trip check passed.")
