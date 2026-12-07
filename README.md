# Project AI-Powered Agentic Workflow for Project Management

Local university-assignment repo. The canonical project README is **[`Agentic workflow/Src/README.md`](Agentic%20workflow/Src/README.md)**; this page maps the repo and phases.

GitHub repo name: `Project-AI-Powered-Agentic-Workflow-for-Project-Management` (spaces in the title become hyphens in the repo slug).

## Phases

| Phase | Focus | Where |
| --- | --- | --- |
| **Planning / orientation** | Goal, scope, folders, commands, deliverables, checklist. | This README; `Agentic workflow/Src/README.md`; `Src/starter/checklist.md`; instructor-provided assignment briefs (not required in repo) |
| **Phase 1 — Agentic Toolkit** | Seven reusable agents + standalone tests + saved outputs. | `Agentic workflow/Src/starter/phase_1/`; `workflow_agents/base_agents.py`; `phase_1/README.md`; `phase_1/outputs/` |
| **Phase 2 — Project Management Workflow** | Plan → route → generate → evaluate → assemble. Pilot: Email Router. | `Src/starter/phase_2/agentic_workflow.py`; `Product-Spec-Email-Router.txt`; `phase_2/README.md`; `phase_2/outputs/`; `Src/starter/reflection.md` |
| **WebUI — optional local testing** | Local-only educational tester for calling unmodified scripts read-only; NOT production. | `Agentic workflow/WebUI/`; `WebUI/README.md` |
| **Validation + submission** | Deterministic mocked checks; runners; allowlisted zip. | `Src/validation/`; `Src/starter/run_all_tests.ps1`; `phase_1/run_phase1_tests.ps1`; `phase_2/run_phase2_tests.ps1`; `Agentic workflow/Submission/` |

**Phase-1 agents:** `DirectPromptAgent`, `AugmentedPromptAgent`, `KnowledgeAugmentedPromptAgent`, `RAGKnowledgePromptAgent`, `EvaluationAgent`, `RoutingAgent`, `ActionPlanningAgent`.

**Phase-2 reuses Phase-1.** Phase 1 and Phase 2 each have a copy of `workflow_agents/base_agents.py`; in Phase 1, copy it into Phase 2 when starting from the original course starter. In this cleaned repo both copies are already included and should remain byte-identical. Phase 2 uses `ActionPlanningAgent`, `RoutingAgent`, `KnowledgeAugmentedPromptAgent`, `EvaluationAgent`. It does not modify Phase 1.

## Folders

```text
Project AI-Powered Agentic Workflow for Project Management
├── README.md
├── .gitignore
├── Agentic workflow/
│   ├── Src/
│   │   ├── README.md              # canonical docs
│   │   ├── requirements.txt       # pandas, openai, python-dotenv, numpy
│   │   ├── .env.example           # copy to Src/.env; NEVER commit Src/.env
│   │   ├── starter/
│   │   │   ├── phase_1/           # 7 agents + 7 scripts + outputs
│   │   │   ├── phase_2/           # agentic_workflow.py + Email Router spec + outputs
│   │   │   ├── reflection.md
│   │   │   ├── checklist.md
│   │   │   └── run_all_tests.ps1
│   │   └── validation/            # fake-client deterministic checks
│   ├── WebUI/                     # FastAPI + React/Vite/TS/Tailwind; local only
│   └── Submission/                # agentic_workflow_submission.zip
└── ...
```

- **`Src/README.md`** — canonical architecture, mermaid diagrams, commands, folder structure, submission rules.
- **`Src/starter/README.md`, `phase_1/README.md`, `phase_2/README.md`** — phase instructions.
- **`Src/starter/reflection.md`** — reflection; not in submission archive.
- **`Src/starter/checklist.md`** — delivery/audit checklist.
- **`Src/validation/README.md`** — how to run checks.
- **`WebUI/README.md`** — run local testing UI; no secrets.

Removed from this clean copy: `Agentic workflow/Docs`, generated `implementation.md`, generated `project_overview.md`, agent-tooling folders (`.claude`, `.opencode`, `.cursor`, `.impeccable`), caches, local `.env`, build output, and old history. No `Src` **code** was changed. Note: retained `Src/README.md` may mention optional course docs that are not copied.

## Tools

- **Python 3.11+** (Windows: `python`, `pip`; this machine: Python 3.14), PowerShell, Git, GitHub CLI (`gh`) for repo creation.
- OpenAI-compatible API key + endpoint. `Src/.env` local only:

```text
OPENAI_API_KEY=your_api_key_here
OPENAI_BASE_URL=https://openai.vocareum.com/v1   # optional
```

- Model/API facts from `Src`: chat `gpt-4.1-mini`, embeddings `text-embedding-3-large`, `temperature=0`, default `OPENAI_BASE_URL=https://openai.vocareum.com/v1`, `timeout=60`, `max_retries=2`.
- **OpenAI-compatible API**, `openai`, `pandas`, `numpy`, `python-dotenv`; not a database or production service.
- **WebUI**: `python -m uvicorn`, FastAPI; `npm`, Vite, React, TypeScript, Tailwind. On Windows, `python -m uvicorn app:app --host 127.0.0.1 --port 8000` is safer than relying on a `uvicorn.exe` on PATH.

### `Src` quick start

```powershell
cd "C:\path\to\Project AI-Powered Agentic Workflow for Project Management\Agentic workflow\Src"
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
cd "C:\path\to\Project AI-Powered Agentic Workflow for Project Management\Agentic workflow\Src"
python .\validation\test_phase1_agents.py
python .\validation\test_phase2_workflow.py
python .\validation\test_rag_roundtrip.py
python .\validation\test_evaluation_agent.py
python .\validation\test_workflow_alternate_prompts.py
python .\validation\test_workflow_resilience.py
```

### WebUI quick start

```powershell
cd "C:\path\to\Project AI-Powered Agentic Workflow for Project Management\Agentic workflow\WebUI\backend"
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000

cd "..\frontend"
npm install
npm run dev
```

## Clean repo + history

This clean copy was made in a **new repo** and should be committed with one fresh history; old repo history is not copied. We recieve fewer accidental files, and it is easier to keep agent notes, generated scaffolding, `Docs`, `.env`, and caches out. It is intentionally easy to start clean. We should seperate code, evidence, and local configuration, and scan before making the GitHub repo public.

**Public repo + GitHub CLI** (review scan first; no secrets):

```powershell
gh auth status
gh repo create jfkproductions/Project-AI-Powered-Agentic-Workflow-for-Project-Management --public --source="." --remote=origin --push
```

If this copy was cloned rather than created with `--source`, then:

```powershell
git remote add origin https://github.com/jfkproductions/Project-AI-Powered-Agentic-Workflow-for-Project-Management.git
git push -u origin main
```

To preserve AND clean old history, don't stop at `git rm`. Use `git filter-repo` in a cloned repo to remove unwanted paths + secrets from history, then force-push only with agreement. `git rm` removes files going forward only. For simple university cleanup with no history needed, this new repo + fresh commit is simpler.

## Not to commit

`.env`, API keys, `Src/.env`, `.opencode/`, `.claude/`, `.cursor/`, `.impeccable/`, `PRODUCT.md`, `Docs`, generated `implementation.md`, generated `project_overview.md`, `__pycache__`, generated CSVs, virtual environments, `node_modules`, `dist`, `.runtime`, logs. Check `.gitignore`. Keep secrets out of public GitHub. Public repo + scan before `--push`. `Src` checksums can verify no code changes; run `Src` validation before + after cleanup.
