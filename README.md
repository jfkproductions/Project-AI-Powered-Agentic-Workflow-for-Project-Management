# Project AI-Powered Agentic Workflow for Project Management

Local university-assignment repo. The canonical project README is **[`Src/README.md`](Src/README.md)**; this page maps the repo, phases, and tools.

GitHub repo name: `Project-AI-Powered-Agentic-Workflow-for-Project-Management` (spaces in the title become hyphens in the repo slug).

## Project phases

| Phase | Focus | Where |
| --- | --- | --- |
| **Planning / orientation** | Goal, scope, folders, commands, deliverables. | This README; `Src/README.md`; instructor-provided assignment briefs (not required in repo) |
| **Phase 1 — Agentic Toolkit** | Seven reusable agents + standalone tests + saved outputs. | `Src/starter/phase_1/`; `Src/starter/phase_1/workflow_agents/base_agents.py`; `Src/starter/phase_1/outputs/` |
| **Phase 2 — Project Management Workflow** | Plan → route → generate → evaluate → assemble. Pilot: Email Router. | `Src/starter/phase_2/agentic_workflow.py`; `Src/starter/phase_2/Product-Spec-Email-Router.txt`; `Src/starter/phase_2/outputs/`; `reflection.md` |
| **Bonus WebUI — optional local testing** | Local-only educational tester for calling unmodified scripts read-only; NOT production. | `Bonus WebUI/`; `Bonus WebUI/README.md` |
| **Validation + submission** | Deterministic mocked checks; runners; allowlisted zip. | `Src/validation/`; `Src/starter/run_all_tests.ps1`; `Src/starter/phase_1/run_phase1_tests.ps1`; `Src/starter/phase_2/run_phase2_tests.ps1`; `Submission/` |

**Phase-1 agents:** `DirectPromptAgent`, `AugmentedPromptAgent`, `KnowledgeAugmentedPromptAgent`, `RAGKnowledgePromptAgent`, `EvaluationAgent`, `RoutingAgent`, `ActionPlanningAgent`.

**Phase-2 reuses Phase-1.** Phase 1 and Phase 2 each have a copy of `workflow_agents/base_agents.py`; in Phase 1, copy it into Phase 2 when starting from the original course starter. In this repo both copies are already included and should remain byte-identical. Phase 2 uses `ActionPlanningAgent`, `RoutingAgent`, `KnowledgeAugmentedPromptAgent`, `EvaluationAgent`. It does not modify Phase 1.

## Folders

```text
Project AI-Powered Agentic Workflow for Project Management
├── Src/
│   ├── README.md              # canonical project docs
│   ├── requirements.txt       # pandas, openai, python-dotenv, numpy
│   ├── .env.example           # copy to Src/.env; NEVER commit Src/.env
│   ├── starter/
│   │   ├── phase_1/           # 7 agents + 7 scripts + outputs
│   │   ├── phase_2/           # agentic_workflow.py + Email Router spec + outputs
│   │   ├── README.md
│   │   ├── run_all_tests.ps1
│   │   └── phase runners
│   └── validation/            # fake-client deterministic checks
├── Submission/                # agentic_workflow_submission.zip
├── Bonus WebUI/               # FastAPI + React/Vite/TS/Tailwind; local only
├── reflection.md              # author reflection; not in submission archive
├── agentic modeling diagrams.md  # flowchart, sequence, C4, architecture diagrams
├── README.md
└── .gitignore
```

- **`Src/README.md`** — canonical architecture, mermaid diagrams, commands, folder structure, submission rules. Its retained upstream links may mention optional course notes that are not in this trimmed repo.
- **`Src/starter/README.md`** — starter instructions.
- **`reflection.md`** — strengths, limitations, proposed improvement; excluded from submission.
- **`Src/validation/README.md`** — how to run checks.
- **`Bonus WebUI/README.md`** — run local testing UI; no secrets.

## Tools

- **Python 3.11+** (Windows: `python`, `pip`; this machine: Python 3.14), PowerShell, Git, GitHub CLI (`gh`).
- OpenAI-compatible API key + endpoint. `Src/.env` local only:

```text
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://openai.vocareum.com/v1   # optional
```

- Model/API facts from `Src`: chat `gpt-4.1-mini`, embeddings `text-embedding-3-large`, `temperature=0`, default `OPENAI_BASE_URL=https://openai.vocareum.com/v1`, `timeout=60`, `max_retries=2`.
- **OpenAI-compatible API**, `openai`, `pandas`, `numpy`, `python-dotenv`; not a database or production service.
- **Bonus WebUI**: `python -m uvicorn`, FastAPI; `npm`, Vite, React, TypeScript, Tailwind. On Windows, `python -m uvicorn app:app --host 127.0.0.1 --port 8000` is safer than relying on a `uvicorn.exe` on PATH.

### `Src` quick start

```powershell
cd "C:\path\to\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src"
Copy-Item .env.example .env       # only if Src/.env doesn't already exist; add key
pip install -r requirements.txt

python .\starter\phase_1\direct_prompt_agent.py
python .\starter\phase_1\augmented_prompt_agent.py
python .\starter\phase_1\knowledge_augmented_prompt_agent.py
python .\starter\phase_1\rag_knowledge_prompt_agent.py
python .\starter\phase_1\evaluation_agent.py
python .\starter\phase_1\routing_agent.py
python .\starter\phase_1\action_planning_agent.py

python .\starter\phase_2\agentic_workflow.py
python .\starter\phase_2\agentic_workflow.py --workflow-prompt "Define only the key product features for the Email Router."

powershell -ExecutionPolicy Bypass -File .\starter\run_all_tests.ps1
```

### Validation without live API

```powershell
cd "C:\path\to\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src"
python .\validation\test_phase1_agents.py
python .\validation\test_phase2_workflow.py
python .\validation\test_rag_roundtrip.py
python .\validation\test_evaluation_agent.py
python .\validation\test_workflow_alternate_prompts.py
python .\validation\test_workflow_resilience.py
```

### Bonus WebUI quick start

```powershell
cd "C:\path\to\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Bonus WebUI\backend"
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000

cd "..\frontend"
npm install
npm run dev
```