# Bonus WebUI — Agentic Workflow Lab

> **Educational prototype — NOT a production system.**
> Local-only, single-user, no auth, no database, no rate limiting, no guarantees.
> It reuses your **unmodified** project code read-only; nothing in `Src/` is changed.
> **This is a university-assignment learning tool, not a production system.**

A simple, professional-looking **frontend + API** to **call and test** your existing
agentic-workflow calls, **prove you can run them**, and **read the output on screen** —
while keeping `C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src` **working and unchanged**.

- **Frontend:** React + Vite + TypeScript + Tailwind (`frontend/`).
- **Backend:** tiny local **FastAPI** (`backend/app.py`, single file) on `http://127.0.0.1:8000`.
- **Reuse:** the API runs your **existing Python scripts AS-IS, unmodified**, in a subprocess.
- **Output:** captured `stdout` + `stderr` are **written to a file inside WebUI** and returned to the frontend.

---

## What it proves

1. **Prove we can run it** — runs your seven **Phase-1** scripts and **Phase-2** workflow unchanged.
2. **Can test our calls** - one *Run* per script; Phase-2 with custom `--workflow-prompt`; saved written outputs; read-only source; clear display of returned values.
3. **Reuses the code** — reads `Src`, never edits it; `Src` still works; `Src` stays byte-for-byte unchanged.

---

## The calls you can test (your scripts, called as-is)

**Phase 1** (`Src/starter/phase_1/`, seven standalone scripts → seven agent classes in `workflow_agents/base_agents.py`):

| Script | Agent | What it tests | Underlying API call |
| --- | --- | --- | --- |
| `direct_prompt_agent.py` | `DirectPromptAgent` | bare prompt → model | `chat.completions.create(model='gpt-4.1-mini', messages=[{'role':'user',...}], temperature=0)` |
| `augmented_prompt_agent.py` | `AugmentedPromptAgent` | persona system prompt | `chat.completions.create(messages=[system,user], temperature=0)` |
| `knowledge_augmented_prompt_agent.py` | `KnowledgeAugmentedPromptAgent` | answer only from injected knowledge | `chat.completions.create(messages=[system+knowledge,user], temperature=0)` |
| `rag_knowledge_prompt_agent.py` | `RAGKnowledgePromptAgent` | chunk → embed → retrieve → answer | `embeddings.create(model='text-embedding-3-large', ...)` + `chat.completions.create(...)`; temp CSVs outside `Src` |
| `evaluation_agent.py` | `EvaluationAgent` | score + correction loop until accepted | worker `respond` + evaluator + correction `chat.completions.create(...)`; `VERDICT/SCORE/CRITERIA`, score ≥ 8 |
| `routing_agent.py` | `RoutingAgent` | cosine routing to best specialist | `embeddings.create(...)` for input + descriptions; cosine; `func(prompt)` |
| `action_planning_agent.py` | `ActionPlanningAgent` | extract ordered steps | `chat.completions.create(...)`; cleaned list; only requested steps |

**Phase 2** (`Src/starter/phase_2/agentic_workflow.py`): `python agentic_workflow.py [--workflow-prompt "..."]`.
Plan → route → generate → evaluate → assemble; reuses Phase-1 agents; reads read-only
`Product-Spec-Email-Router.txt`; **consolidated project plan** (`*** Consolidated Project Plan ***`,
`--- User Stories ---`, `--- Product Features ---`, `--- Engineering Tasks ---`) + `*** Failure Summary ***`;
default prompt `Produce a project plan with three steps only: 1. Define user stories. 2. Define product features. 3. Define engineering tasks.`

**Model/endpoint (from `Src`, read-only):** chat `gpt-4.1-mini`, embeddings `text-embedding-3-large`,
`temperature=0`, `OPENAI_BASE_URL` default `https://openai.vocareum.com/v1`, `timeout=60`, `max_retries=2`.

---

## Run it locally (simple)

Prereqs: **Node v26 + npm**, **Python 3.11+** (this machine: `python`, Python 3.14), and your `Src` dependencies.

```powershell
# 1) Backend
cd "C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Bonus WebUI\backend"
pip install -r requirements.txt                 # tiny local web layer
pip install -r "..\..\Src\requirements.txt"     # openai, pandas, numpy, python-dotenv (once; does NOT modify Src)
python -m uvicorn app:app --host 127.0.0.1 --port 8000

# 2) Frontend (another terminal)
cd "C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Bonus WebUI\frontend"
npm install
npm run dev                                      # http://127.0.0.1:5173
```

Open **http://127.0.0.1:5173**.

### Credentials (your existing `Src/.env`, read-only)

The backend reads `Src/.env` **server-side**. `OPENAI_API_KEY` and optional `OPENAI_BASE_URL`
are used by your unmodified scripts. **The key is never sent to the browser, printed, logged, returned, or written.**
We never create or edit `Src/.env`.

```text
OPENAI_API_KEY=...                                  # your key (server-side only)
OPENAI_BASE_URL=https://openai.vocareum.com/v1      # optional
```

**No offline mock.** Scripts run for real. `Src/.env` is local and not checked in; it is not a security risk
**as long as it is never committed**. The backend reads `OPENAI_API_KEY` **server-side**; **nothing is sent to the
frontend**, nothing is printed/logged/returned. **You do not need any WebUI `.env`.** The key is known to the backend,
never the browser.

---

## Src is read-only and still works

- Scripts run **as-is, unmodified**; only read.
- **`PYTHONDONTWRITEBYTECODE=1`** → no new `__pycache__` in `Src`.
- Subprocess **`cwd`** is `WebUI/.runtime/scratch`, **not `Src`**.
- Outputs are written **only** under `WebUI/.runtime/outputs/` (gitignored).
- RAG temp CSVs go to a `tempfile.TemporaryDirectory` outside `Src`; Phase-2 writes nothing.
- `load_dotenv` only **reads** `Src/.env`; nothing in `Src` is created, edited, renamed, or moved.
- `Src`'s own unmodified checks still pass (`python -m pytest Src\validation`, and `Src\starter\run_all_tests.ps1` when a key is present).
- Recommended check: snapshot `Src` checksums before/after and diff → **zero changes**.

---

## API (local; prefix `/api`)

- `GET /api/health`
- `GET /api/config` — **non-secret only**: `has_api_key` (bool), `base_url`, `chat_model`, `embedding_model`, `min_acceptance_score`, `evaluator_instructions`, `srct_readonly`, `not_production_remark`, … (**never the key**)
- `GET /api/not-production` — the remark.
- `GET /api/scripts` — catalog of the seven Phase-1 + Phase-2 scripts (read-only metadata).
- `GET /api/scripts/{id}/source` — read-only source.
- `POST /api/scripts/{id}/run` - **run script as-is**; returns `{ returncode, ok, stdout, stderr, output, duration_seconds, command, output_file, output_file_name, srct_readonly, not_production_remark, ... }`.
- `POST /api/phase2/run` `{ "workflow_prompt": "..." }` - **run Phase-2 as-is**; adds `sections{user_stories,product_features,engineering_tasks,failure_summary}`.
- `GET /api/phase2/default-prompt`, `GET /api/phase2/spec`.
- `GET /api/outputs`, `GET /api/outputs/{name}` — list/read saved written output files (WebUI-local only).
- `GET /api/source?path=...`, `GET /api/assignment` — read-only source + assignment docs (`Src/README.md`, `starter/reflection.md`, `Product-Spec-Email-Router.txt`, `reflection.md`, …; `.env`/secrets excluded).
- No offline mock.

### Output written to file

Every run writes captured output to `WebUI/.runtime/outputs/<id>-<UTCtimestamp>.txt` with a small header
(script, returncode, command, `Src` read-only note) and returns its `output_file` + content.

---

## Educational layer (university assignment)

- **Overview** — what it proves; architecture; run instructions; glossary; non-secret key/endpoint status.
- **Phase-1 scripts** — per call: plain-English *what it tests*, **underlying API call**, knowledge source,
  `sample_command`, example, *what you should see*, **read-only source**, **Run**, live output.
- **Phase-2** — `--workflow-prompt`, default, product spec, plan→route→generate→evaluate→assemble, sections.
- **Saved outputs** — written files.
- **Assignment** — read-only `Src/README`, `starter/README`, `reflection.md`, `Product-Spec-Email-Router.txt`, product overview.
- **Source** — read-only viewer for `base_agents.py`, `agentic_workflow.py`, the seven scripts, spec.
- **Architecture** — C4 + `WebUI`↔`Src` boundary + why `Src` is unchanged.

Professional + educational styling; light/dark; visible focus; keyboard nav; responsive; reduced-motion; SVG icons (no emoji).

---

## Not a production system

This is an **educational prototype**, **not a production system**: local-only, single-user, no auth, no DB,
no rate limiting, no auditing, no SLA. Keys are handled simply and server-side; `Src` is read-only;
No offline mock. For real or **submission** outputs, use `Src`'s own unmodified runners
(`Src\starter\phase_1\*.ps1`, `Src\starter\phase_2\*.ps1`, `Src\starter\run_all_tests.ps1`) and `Src/Submission`.

---

## Scope boundaries

WebUI adds **only** new files under `C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Bonus WebUI\`.
It **never** modifies, adds, renames, or deletes anything in `C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src`.
