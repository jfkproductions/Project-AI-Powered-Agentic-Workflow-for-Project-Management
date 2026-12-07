"""Reusable agent classes for the Agentic Toolkit.

The classes in this module are intentionally small. Each class owns one
responsibility and receives its configuration through the constructor.

One OpenAI-compatible client is created per agent instance and reused for
every call. The shared client keeps the configured timeout and retry limits
and never logs credentials.
"""

from __future__ import annotations

import ast
import csv
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Callable,
    Dict,
    List,
    Optional,
    Protocol,
    TypedDict,
    Union,
    runtime_checkable,
)

import numpy as np
import pandas as pd
from openai import OpenAI

if TYPE_CHECKING:  # pragma: no cover - typing only
    from openai.types.chat import ChatCompletion

DEFAULT_BASE_URL = "https://openai.vocareum.com/v1"
CHAT_MODEL = "gpt-4.1-mini"
EMBEDDING_MODEL = "text-embedding-3-large"

# Minimum evaluator score (0-10) required to accept a worker response.
MIN_ACCEPTANCE_SCORE = 8.0

# Exact evaluator output contract requested from the evaluation model.
EVALUATOR_INSTRUCTIONS = (
    "Respond in exactly this format:\n"
    "VERDICT: YES or NO\n"
    "SCORE: 0-10\n"
    "CRITERIA: criterion-by-criterion feedback"
)

# Role-specific quality criteria layered on top of the structural criteria.
ROLE_QUALITY_CRITERIA: Dict[str, str] = {
    "Product Manager": (
        "correct user-story structure "
        "(As a [type of user], I want [an action or feature] so that [benefit/value]); "
        "product-spec grounding (every story traces to the supplied product specification); "
        "distinct persona/action/value (each story has a distinct persona, action, and value)"
    ),
    "Program Manager": (
        "valid feature structure "
        "(Feature Name, Description, Key Functionality, User Benefit); "
        "grouping quality (related stories grouped into cohesive, non-duplicated features); "
        "traceability to stories (each feature references the user stories it groups); "
        "product-spec grounding (features trace to the product specification)"
    ),
    "Development Engineer": (
        "valid task structure "
        "(Task ID, Task Title, Related User Story, Description, Acceptance Criteria, "
        "Estimated Effort, Dependencies); "
        "story traceability (every task references a real user story); "
        "acceptance criteria (specific, testable completion requirements); "
        "dependencies (correct ordering, no missing or circular dependencies); "
        "technical completeness (no missing engineering work)"
    ),
}


def quality_criteria_for_role(role: str) -> str:
    """Return role-specific quality criteria for a known specialist role.

    Unknown roles fall back to a generic instruction so callers never crash.
    """
    return ROLE_QUALITY_CRITERIA.get(
        role,
        "clear structure, correctness, and completeness relative to the request",
    )


class RoutingEntry(TypedDict):
    """One routable specialist: a name, a description, and a callable."""

    name: str
    description: str
    func: "RoutingFunc"


RoutingFunc = Callable[[str], str]


class EvaluationResult(TypedDict):
    """Exact result keys returned by EvaluationAgent.evaluate()."""

    final_response: str
    evaluation: str
    iterations: int


class ChunkRecord(TypedDict, total=False):
    """A persisted text chunk plus optional positional metadata."""

    chunk_id: int
    text: str
    chunk_size: int
    start_char: int
    end_char: int


@runtime_checkable
class SupportsRespond(Protocol):
    """Any worker agent that can answer a text prompt with text."""

    def respond(self, prompt: str) -> str: ...


class WorkerAgentError(RuntimeError):
    """Raised when the worker agent under evaluation fails."""


class EvaluationError(RuntimeError):
    """Raised when the evaluator model call fails."""


class RoutingError(RuntimeError):
    """Raised when routing cannot select a specialist."""


def _require_api_key(openai_api_key: str) -> str:
    """Return a non-empty API key or raise a clear configuration error."""
    if not isinstance(openai_api_key, str) or not openai_api_key.strip():
        raise ValueError("A non-empty OpenAI API key is required.")
    return openai_api_key.strip()


def _get_base_url(base_url: Optional[str] = None) -> str:
    """Resolve the API endpoint without hard-coding credentials."""
    return base_url or os.getenv("OPENAI_BASE_URL", DEFAULT_BASE_URL)


def _build_client(openai_api_key: str, base_url: Optional[str] = None) -> OpenAI:
    """Create an OpenAI-compatible client with bounded retries."""
    return OpenAI(
        base_url=_get_base_url(base_url),
        api_key=openai_api_key,
        timeout=60.0,
        max_retries=2,
    )


def _response_text(response: Union["ChatCompletion", object]) -> str:
    """Extract text content from a chat completion response."""
    content = response.choices[0].message.content  # type: ignore[attr-defined]
    if content is None:
        raise RuntimeError("The model returned an empty response.")
    return content


def _cosine_similarity(vector_one: List[float], vector_two: List[float]) -> float:
    """Return a safe cosine similarity for two embedding vectors."""
    first = np.asarray(vector_one, dtype=float)
    second = np.asarray(vector_two, dtype=float)
    denominator = np.linalg.norm(first) * np.linalg.norm(second)
    if denominator == 0:
        return 0.0
    return float(np.dot(first, second) / denominator)


def evaluation_is_accepted(evaluation: str) -> bool:
    """Return True when an evaluation accepts the response.

    Acceptance requires a YES verdict and, when a numeric score is present,
    a score of at least ``MIN_ACCEPTANCE_SCORE`` out of 10. Structured output
    uses ``VERDICT: YES or NO`` and ``SCORE: 0-10`` lines. For backward
    compatibility, a plain ``Yes`` (without a score) is still accepted and a
    plain ``No`` rejected when no ``VERDICT`` marker is present.
    """
    if not isinstance(evaluation, str):
        return False

    text = evaluation.strip()
    if not text:
        return False

    verdict_match = re.search(r"VERDICT\s*:\s*(YES|NO)\b", text, flags=re.IGNORECASE)
    structured = verdict_match is not None
    if verdict_match:
        verdict_yes = verdict_match.group(1).upper() == "YES"
    else:
        normalized = text.lower().lstrip("*# ").strip()
        verdict_yes = normalized.startswith("yes")

    score_match = re.search(
        r"SCORE\s*:\s*(\d+(?:\.\d+)?)\s*(?:/\s*10)?",
        text,
        flags=re.IGNORECASE,
    )
    score: Optional[float] = float(score_match.group(1)) if score_match else None

    if structured:
        # Strict rule: structured verdicts require a numeric score >= threshold.
        score_ok = score is not None and score >= MIN_ACCEPTANCE_SCORE
    else:
        # Backward compatibility: simple Yes/No mocks need no score, but a
        # score, when present, must still meet the threshold.
        score_ok = score is None or score >= MIN_ACCEPTANCE_SCORE

    return verdict_yes and score_ok


class DirectPromptAgent:
    """Send a user prompt directly to the model without a system prompt."""

    def __init__(self, openai_api_key: str, base_url: Optional[str] = None):
        self.openai_api_key = _require_api_key(openai_api_key)
        self.base_url = _get_base_url(base_url)
        self._client = _build_client(self.openai_api_key, self.base_url)

    def respond(self, prompt: str) -> str:
        """Return the model response text for a direct user prompt."""
        response = self._client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        return _response_text(response)


class AugmentedPromptAgent:
    """Apply a predefined persona to every response."""

    def __init__(self, openai_api_key: str, persona: str, base_url: Optional[str] = None):
        self.openai_api_key = _require_api_key(openai_api_key)
        self.persona = persona
        self.base_url = _get_base_url(base_url)
        self._client = _build_client(self.openai_api_key, self.base_url)

    def respond(self, input_text: str) -> str:
        """Return a response written in the configured persona."""
        system_prompt = (
            f"Assume the following persona: {self.persona}\n"
            "Forget all previous context. Answer only from this persona."
        )
        response = self._client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": input_text},
            ],
            temperature=0,
        )
        return _response_text(response)


class KnowledgeAugmentedPromptAgent:
    """Answer only from explicit knowledge supplied at construction time."""

    def __init__(
        self,
        openai_api_key: str,
        persona: str,
        knowledge: str,
        base_url: Optional[str] = None,
    ):
        self.persona = persona
        self.knowledge = knowledge
        self.openai_api_key = _require_api_key(openai_api_key)
        self.base_url = _get_base_url(base_url)
        self._client = _build_client(self.openai_api_key, self.base_url)

    def respond(self, input_text: str) -> str:
        """Return an answer grounded in the supplied knowledge."""
        persona_text = self.persona.strip()
        if persona_text.lower().startswith("you are "):
            persona_intro = persona_text
        else:
            persona_intro = f"You are {persona_text}"

        system_prompt = (
            f"{persona_intro} knowledge-based assistant. "
            "Forget all previous context.\n"
            "Use only the following knowledge to answer, do not use your own "
            f"knowledge: {self.knowledge}\n"
            "Answer the prompt based on this knowledge, not your own."
        )
        response = self._client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": input_text},
            ],
            temperature=0,
        )
        return _response_text(response)


class RAGKnowledgePromptAgent:
    """Retrieval-augmented agent that answers from the closest text chunk.

    The design follows the provided course implementation. The small changes
    here make chunk persistence reliable, isolate generated files when
    requested, validate chunk settings, reuse one client, and replace unsafe
    evaluation of serialized embeddings.
    """

    def __init__(
        self,
        openai_api_key: str,
        persona: str,
        chunk_size: int = 2000,
        chunk_overlap: int = 100,
        base_url: Optional[str] = None,
        work_dir: Optional[str] = None,
    ):
        if not isinstance(chunk_size, int) or chunk_size < 1:
            raise ValueError("chunk_size must be a positive integer.")
        if not isinstance(chunk_overlap, int) or chunk_overlap < 0:
            raise ValueError("chunk_overlap must be zero or greater.")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size.")

        self.persona = persona
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.openai_api_key = _require_api_key(openai_api_key)
        self.base_url = _get_base_url(base_url)
        self.work_dir = Path(work_dir) if work_dir else Path.cwd()
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.unique_filename = (
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}.csv"
        )
        self._client = _build_client(self.openai_api_key, self.base_url)

    def get_embedding(self, text: str) -> List[float]:
        """Return an embedding vector for text."""
        response = self._client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text,
            encoding_format="float",
        )
        return response.data[0].embedding

    def calculate_similarity(self, vector_one: List[float], vector_two: List[float]) -> float:
        """Return the cosine similarity between two vectors."""
        return _cosine_similarity(vector_one, vector_two)

    def _chunk_path(self) -> Path:
        return self.work_dir / f"chunks-{self.unique_filename}"

    def _embedding_path(self) -> Path:
        return self.work_dir / f"embeddings-{self.unique_filename}"

    def _write_chunks(self, chunks: List[ChunkRecord]) -> None:
        with self._chunk_path().open("w", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=["text", "chunk_size"])
            writer.writeheader()
            for chunk in chunks:
                writer.writerow({key: chunk[key] for key in ("text", "chunk_size")})

    def chunk_text(self, text: str) -> List[ChunkRecord]:
        """Split text into chunks and persist the chunk metadata."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text must be a non-empty string.")

        text = re.sub(r"[ \t]+", " ", text).strip()

        if len(text) <= self.chunk_size:
            chunks: List[ChunkRecord] = [{"chunk_id": 0, "text": text, "chunk_size": len(text)}]
            self._write_chunks(chunks)
            return chunks

        chunks = []
        start = 0
        chunk_id = 0
        separator = "\n"

        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            if separator in text[start:end]:
                end = start + text[start:end].rindex(separator) + len(separator)

            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "text": text[start:end],
                    "chunk_size": end - start,
                    "start_char": start,
                    "end_char": end,
                }
            )

            if end == len(text):
                break

            start = max(end - self.chunk_overlap, start + 1)
            chunk_id += 1

        self._write_chunks(chunks)
        return chunks

    def calculate_embeddings(self) -> pd.DataFrame:
        """Calculate embeddings for each stored chunk."""
        dataframe = pd.read_csv(self._chunk_path(), encoding="utf-8")
        dataframe["embeddings"] = dataframe["text"].apply(self.get_embedding)
        dataframe.to_csv(self._embedding_path(), encoding="utf-8", index=False)
        return dataframe

    def find_prompt_in_knowledge(self, prompt: str) -> str:
        """Answer a prompt from the most similar stored chunk."""
        prompt_embedding = self.get_embedding(prompt)
        dataframe = pd.read_csv(self._embedding_path(), encoding="utf-8")
        dataframe["embeddings"] = dataframe["embeddings"].apply(ast.literal_eval)
        dataframe["similarity"] = dataframe["embeddings"].apply(
            lambda embedding: self.calculate_similarity(prompt_embedding, embedding)
        )

        best_chunk = dataframe.loc[dataframe["similarity"].idxmax(), "text"]

        persona_text = self.persona.strip().rstrip(",.")
        if persona_text.lower().startswith("you are "):
            persona_intro = persona_text
        else:
            persona_intro = f"You are {persona_text}"

        response = self._client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"{persona_intro}, a knowledge-based assistant. "
                        "Forget previous context."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Answer based only on this information: {best_chunk}. "
                        f"Prompt: {prompt}"
                    ),
                },
            ],
            temperature=0,
        )
        return _response_text(response)


class EvaluationAgent:
    """Evaluate a worker response and request corrections until accepted.

    The evaluator is instructed to return ``VERDICT: YES or NO``,
    ``SCORE: 0-10`` and ``CRITERIA`` lines. A response is accepted only when
    the verdict is YES and any provided score is at least
    ``MIN_ACCEPTANCE_SCORE``. A plain ``Yes`` without a score is still
    accepted for backward compatibility with simple mocked evaluators.
    ``evaluate()`` returns exactly ``final_response``, ``evaluation``, and
    ``iterations``.
    """

    def __init__(
        self,
        openai_api_key: str,
        persona: str,
        evaluation_criteria: str,
        agent_to_evaluate: SupportsRespond,
        max_interactions: int,
        base_url: Optional[str] = None,
    ):
        if not hasattr(agent_to_evaluate, "respond"):
            raise TypeError("agent_to_evaluate must provide a respond method.")
        if not isinstance(max_interactions, int) or max_interactions < 1:
            raise ValueError("max_interactions must be a positive integer.")

        self.openai_api_key = _require_api_key(openai_api_key)
        self.persona = persona
        self.evaluation_criteria = evaluation_criteria
        self.agent_to_evaluate = agent_to_evaluate
        self.max_interactions = max_interactions
        self.base_url = _get_base_url(base_url)
        self._client = _build_client(self.openai_api_key, self.base_url)

    def _evaluate_response(self, final_response: str) -> str:
        """Ask the evaluator model to score a worker response."""
        evaluation_prompt = (
            f"Does the following answer: {final_response}\n"
            f"Meet this criteria: {self.evaluation_criteria}\n"
            f"{EVALUATOR_INSTRUCTIONS}"
        )
        try:
            response = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[
                    {"role": "system", "content": self.persona},
                    {"role": "user", "content": evaluation_prompt},
                ],
                temperature=0,
            )
            return _response_text(response).strip()
        except Exception as exc:  # noqa: BLE001 - re-raised as EvaluationError
            raise EvaluationError(f"Evaluator model call failed: {exc}") from exc

    def _correction_instructions(self, evaluation: str) -> str:
        """Generate concise correction instructions for a rejected response."""
        instruction_prompt = (
            "Provide instructions to fix an answer based on these reasons "
            f"why it is incorrect: {evaluation}"
        )
        try:
            response = self._client.chat.completions.create(
                model=CHAT_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an evaluation assistant. Give concise, "
                            "specific correction instructions."
                        ),
                    },
                    {"role": "user", "content": instruction_prompt},
                ],
                temperature=0,
            )
            return _response_text(response).strip()
        except Exception as exc:  # noqa: BLE001 - re-raised as EvaluationError
            raise EvaluationError(f"Correction-instruction call failed: {exc}") from exc

    def evaluate(self, initial_prompt: str) -> EvaluationResult:
        """Run the worker/evaluator loop and return the required result keys."""
        prompt_to_evaluate = initial_prompt
        final_response = ""
        evaluation = ""
        iterations = 0

        for interaction in range(self.max_interactions):
            iterations = interaction + 1
            print(f"\n--- Interaction {iterations} ---")

            print(" Step 1: Worker agent generates a response to the prompt")
            print(f"Prompt:\n{prompt_to_evaluate}")
            try:
                final_response = self.agent_to_evaluate.respond(prompt_to_evaluate)
            except Exception as exc:  # noqa: BLE001 - re-raised as WorkerAgentError
                raise WorkerAgentError(f"Worker agent failed: {exc}") from exc
            print(f"Worker Agent Response:\n{final_response}")

            print(" Step 2: Evaluator agent judges the response")
            evaluation = self._evaluate_response(final_response)
            print(f"Evaluator Agent Evaluation:\n{evaluation}")

            print(" Step 3: Check if evaluation is positive")
            if evaluation_is_accepted(evaluation):
                print("Final solution accepted.")
                break

            print(" Step 4: Generate instructions to correct the response")
            instructions = self._correction_instructions(evaluation)
            print(f"Instructions to fix:\n{instructions}")

            print(" Step 5: Send feedback to worker agent for refinement")
            prompt_to_evaluate = (
                f"The original prompt was: {initial_prompt}\n"
                f"The response to that prompt was: {final_response}\n"
                "It has been evaluated as incorrect.\n"
                f"Make only these corrections, do not alter content validity: "
                f"{instructions}"
            )

        return {
            "final_response": final_response,
            "evaluation": evaluation,
            "iterations": iterations,
        }


class RoutingAgent:
    """Route a prompt to the most similar agent description."""

    def __init__(
        self,
        openai_api_key: str,
        agents: Optional[List[RoutingEntry]] = None,
        base_url: Optional[str] = None,
    ):
        self.openai_api_key = _require_api_key(openai_api_key)
        self.agents: List[RoutingEntry] = agents or []
        self.base_url = _get_base_url(base_url)
        self.last_selected_agent: Optional[RoutingEntry] = None
        self._client = _build_client(self.openai_api_key, self.base_url)

    def get_embedding(self, text: str) -> List[float]:
        """Return an embedding vector for text."""
        response = self._client.embeddings.create(
            model=EMBEDDING_MODEL,
            input=text,
            encoding_format="float",
        )
        return response.data[0].embedding

    def route(self, user_input: str) -> str:
        """Select the best route and return the selected function result."""
        self.last_selected_agent = None
        if not self.agents:
            return "Sorry, no suitable agent could be selected."

        try:
            input_embedding = self.get_embedding(user_input)
            best_agent: Optional[RoutingEntry] = None
            best_score = -1.0

            for agent in self.agents:
                if not all(key in agent for key in ("name", "description", "func")):
                    continue
                agent_embedding = self.get_embedding(agent["description"])
                similarity = _cosine_similarity(input_embedding, agent_embedding)
                print(similarity)

                if similarity > best_score:
                    best_score = similarity
                    best_agent = agent
        except Exception as exc:  # noqa: BLE001 - re-raised as RoutingError
            raise RoutingError(f"Routing failed for prompt: {exc}") from exc

        if best_agent is None:
            return "Sorry, no suitable agent could be selected."

        self.last_selected_agent = best_agent
        print(
            f"[Router] Best agent: {best_agent['name']} "
            f"(score={best_score:.3f})"
        )
        return best_agent["func"](user_input)


class ActionPlanningAgent:
    """Extract a clean list of action steps from a user prompt."""

    def __init__(
        self,
        openai_api_key: str,
        knowledge: str,
        base_url: Optional[str] = None,
    ):
        self.openai_api_key = _require_api_key(openai_api_key)
        self.knowledge = knowledge
        self.base_url = _get_base_url(base_url)
        self._client = _build_client(self.openai_api_key, self.base_url)

    def extract_steps_from_prompt(self, prompt: str) -> List[str]:
        """Return the steps requested by a prompt."""
        system_prompt = (
            "You are an action planning agent. Using your knowledge, you "
            "extract from the user prompt the steps requested to complete "
            "the action the user is asking for. You return the steps as a "
            "list. Only return the steps in your knowledge. Only return the "
            "steps the user explicitly asks for; never add stages that are "
            "not requested. Forget any previous context. "
            f"This is your knowledge: {self.knowledge}"
        )
        response = self._client.chat.completions.create(
            model=CHAT_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
        )

        response_text = _response_text(response)
        steps: List[str] = []
        ignored_headings = {"steps", "action steps", "here are the steps"}

        for line in response_text.splitlines():
            cleaned = line.strip()
            if not cleaned:
                continue
            cleaned = re.sub(
                r"^step\s*\d+\s*[:.)-]\s*",
                "",
                cleaned,
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", cleaned).strip()
            if not cleaned:
                continue
            if cleaned.lower().rstrip(":") in ignored_headings:
                continue
            steps.append(cleaned)

        return steps


__all__ = [
    "ActionPlanningAgent",
    "AugmentedPromptAgent",
    "DirectPromptAgent",
    "EvaluationAgent",
    "EvaluationError",
    "EvaluationResult",
    "KnowledgeAugmentedPromptAgent",
    "RAGKnowledgePromptAgent",
    "RoutingAgent",
    "RoutingEntry",
    "RoutingError",
    "RoutingFunc",
    "WorkerAgentError",
    "ChunkRecord",
    "SupportsRespond",
    "ROLE_QUALITY_CRITERIA",
    "MIN_ACCEPTANCE_SCORE",
    "EVALUATOR_INSTRUCTIONS",
    "evaluation_is_accepted",
    "quality_criteria_for_role",
]
