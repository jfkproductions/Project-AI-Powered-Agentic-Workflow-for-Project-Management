# Validation Harness

These deterministic checks use fake OpenAI clients. They do not call the live API and do not require a key. They are development checks and are **not** included in the submission archive.

## Run

```powershell
cd "C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src"

python .\validation\test_phase1_agents.py
python .\validation\test_phase2_workflow.py
python .\validation\test_rag_roundtrip.py
python .\validation\test_evaluation_agent.py
python .\validation\test_workflow_alternate_prompts.py
python .\validation\test_workflow_resilience.py
```

Or run all six plus live Phase 1 / Phase 2 via `Src\starter\run_all_tests.ps1`.

## Coverage

- `test_phase1_agents.py`
  - Direct prompt has no system message.
  - Persona and knowledge instructions are present.
  - Evaluation retries and returns exact keys.
  - Routing selects the highest cosine similarity.
  - Action planning removes numbering and blank lines.
  - RAG chunk files are isolated.

- `test_phase2_workflow.py`
  - Three specialist routes.
  - Evaluator support functions.
  - Required story, feature, and task output labels.
  - Consolidated output sections. (Original mocked workflow preserved.)

- `test_rag_roundtrip.py`
  - Embedding CSV round trip.
  - Safe embedding deserialization.
  - Retrieved answer.

- `test_evaluation_agent.py`
  - VERDICT/SCORE/CRITERIA format requested.
  - Accepted high-quality response (YES + score >= 8).
  - Rejected low-score response; verdict-NO rejection; score boundaries (8/9/10 vs 7.9/5/0).
  - Retry and correction behavior; correction instructions fed back.
  - Exact result-key compliance (`final_response`, `evaluation`, `iterations`).
  - Backward compatibility with simple Yes/No mocked evaluators.
  - Role-specific quality criteria (Product Manager / Program Manager / Development Engineer).
  - Typed `WorkerAgentError` / `EvaluationError`.
  - Phase 1 and Phase 2 agent libraries byte-identical.

- `test_workflow_alternate_prompts.py`
  - `--workflow-prompt` CLI; preserved default three-stage plan.
  - At least two prompt types (full plan; features-only; stories-only; stories-plus-tasks).
  - Dynamic step extraction; only requested specialists run.
  - Missing sections produce clear warnings, not crashes.
  - Original outputs preserved.

- `test_workflow_resilience.py`
  - Simulate router (routing) failure; evaluator failure; worker failure.
  - Concise credential-free error; failed role + step + stage recorded.
  - Continue independent steps; preserve successful outputs; `*** Failure Summary ***`.
  - Clean exit; no traceback for recoverable step failures; no credentials.
  - Secret scrubbing; no-credential logging; sorry-string fallback.
