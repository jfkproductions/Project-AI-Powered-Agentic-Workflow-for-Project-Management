"""WebUI backend - local-only educational prototype. NOT a production system.

Simple local API for a university-assignment frontend.

Deliberately simple:
  * Reuse the project's own code READ-ONLY. We never modify `Src/`.
  * The API CALLS THE EXISTING PYTHON SCRIPTS AS-IS, unmodified, in a subprocess,
    and returns what they produce ("prove we can run it" + "can test our calls").
  * We capture stdout + stderr, WRITE OUTPUT TO A FILE inside WebUI, and return
    that written output to the frontend ("returns written file output").
  * No production hardening: no auth, no DB, no rate limiting, no deployment.
  * NO offline mock. The scripts run for real. Credentials come from your
    EXISTING `Src/.env`, read SERVER-SIDE only; key is never sent to the browser,
    never printed, logged, returned, or written. `OPENAI_BASE_URL` is honored.
    `Src/.env` is local and not checked in; nothing extra is needed in WebUI.
    You do not need any WebUI `.env`. No secret is ever sent from frontend/backend.
  * Nothing is written into `Src/`. We set PYTHONDONTWRITEBYTECODE=1, run the
    subprocess in a WebUI scratch directory, write outputs only under WebUI,
    and never create/edit `Src/.env`. `Src` code still works, unchanged.

Backend working directory: WebUI/backend   (run `uvicorn app:app --port 8000`)
Run locally:
    uvicorn app:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

# --------------------------------------------------------------------------- #
# Paths - everything WebUI writes stays OUTSIDE Src.
# --------------------------------------------------------------------------- #
WEBUI_ROOT = Path(__file__).resolve().parent.parent            # .../Agentic workflow/WebUI
PROJECT_ROOT = WEBUI_ROOT.parent                               # .../Agentic workflow
SRC_ROOT = PROJECT_ROOT / "Src"                                # read-only
PHASE1_DIR = SRC_ROOT / "starter" / "phase_1"                  # read-only
PHASE2_DIR = SRC_ROOT / "starter" / "phase_2"                  # read-only
ENV_FILE = SRC_ROOT / ".env"                                   # read-only; never exposed

RUNTIME_DIR = WEBUI_ROOT / ".runtime"                          # WebUI-local scratch (gitignored)
OUTPUTS_DIR = RUNTIME_DIR / "outputs"                          # saved written output files
SCRATCH_DIR = RUNTIME_DIR / "scratch"                          # subprocess cwd (not Src)
TMP_DIR = RUNTIME_DIR / "tmp"
for _d in (OUTPUTS_DIR, SCRATCH_DIR, TMP_DIR):
    _d.mkdir(parents=True, exist_ok=True)

sys.dont_write_bytecode = True                                  # no __pycache__ in Src

# --------------------------------------------------------------------------- #
# Constants mirrored from Src (display only; code NOT modified).
# --------------------------------------------------------------------------- #
DEFAULT_BASE_URL = "https://openai.vocareum.com/v1"
CHAT_MODEL = "gpt-4.1-mini"
EMBEDDING_MODEL = "text-embedding-3-large"
MIN_ACCEPTANCE_SCORE = 8.0
EVALUATOR_INSTRUCTIONS = (
    "Respond in exactly this format:\n"
    "VERDICT: YES or NO\n"
    "SCORE: 0-10\n"
    "CRITERIA: criterion-by-criterion feedback"
)
DEFAULT_WORKFLOW_PROMPT = (
    "Produce a project plan with three steps only: "
    "1. Define user stories. "
    "2. Define product features. "
    "3. Define engineering tasks."
)

_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.=]{8,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+"),
)

def _scrub(text: str, max_len: int = 500) -> str:
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("***", out)
    return out[:max_len]

# --------------------------------------------------------------------------- #
# Catalog of the existing, unmodified scripts.
# --------------------------------------------------------------------------- #
PHASE1_SCRIPTS: List[Dict[str, Any]] = [
    {"id": "direct-prompt", "file": "direct_prompt_agent.py", "agent": "DirectPromptAgent", "method": "respond",
     "title": "Direct Prompt Agent",
     "what_it_tests": "Send a user prompt straight to the model. No system prompt, no external knowledge.",
     "underlying_api_call": "client.chat.completions.create(model='gpt-4.1-mini', messages=[{'role':'user','content':prompt}], temperature=0)",
     "knowledge_source": "General model knowledge from training only.",
     "sample_command": r"python .\starter\phase_1\direct_prompt_agent.py",
     "example_prompt": "What is the Capital of France?",
     "proves": "Your model + key work, and a bare chat completion returns text."},
    {"id": "augmented-prompt", "file": "augmented_prompt_agent.py", "agent": "AugmentedPromptAgent", "method": "respond",
     "title": "Augmented Prompt Agent (persona)",
     "what_it_tests": "Apply a predefined persona via a system prompt on every response.",
     "underlying_api_call": "client.chat.completions.create(model='gpt-4.1-mini', messages=[system,user], temperature=0)",
     "knowledge_source": "General model knowledge; the system prompt changes tone/structure, not facts.",
     "sample_command": r"python .\starter\phase_1\augmented_prompt_agent.py",
     "example_prompt": "What is the capital of France?",
     "proves": "A system persona is applied while using general knowledge."},
    {"id": "knowledge-augmented", "file": "knowledge_augmented_prompt_agent.py", "agent": "KnowledgeAugmentedPromptAgent", "method": "respond",
     "title": "Knowledge-Augmented Prompt Agent",
     "what_it_tests": "Answer ONLY from explicit knowledge supplied at construction time.",
     "underlying_api_call": "client.chat.completions.create(model='gpt-4.1-mini', messages=[system+knowledge,user], temperature=0)",
     "knowledge_source": "Only the knowledge you inject; model must not use its own knowledge.",
     "sample_command": r"python .\starter\phase_1\knowledge_augmented_prompt_agent.py",
     "example_prompt": "What is the capital of France?",
     "proves": "Knowledge grounding overrides model memory (e.g. 'capital is London')."},
    {"id": "rag", "file": "rag_knowledge_prompt_agent.py", "agent": "RAGKnowledgePromptAgent", "method": "chunk_text -> calculate_embeddings -> find_prompt_in_knowledge",
     "title": "RAG Knowledge Prompt Agent",
     "what_it_tests": "Retrieval-augmented generation: split knowledge, embed chunks, answer from the most similar chunk.",
     "underlying_api_call": "client.embeddings.create(model='text-embedding-3-large', ...) + client.chat.completions.create(...)",
     "knowledge_source": "Closest chunk by cosine similarity; chunk CSVs go to a temp dir outside Src.",
     "sample_command": r"python .\starter\phase_1\rag_knowledge_prompt_agent.py",
     "example_prompt": "What is the podcast that Clara hosts about?",
     "proves": "Chunking + embeddings + retrieval; chunk_size/overlap validation; temp-dir isolation."},
    {"id": "evaluation", "file": "evaluation_agent.py", "agent": "EvaluationAgent", "method": "evaluate",
     "title": "Evaluation Agent",
     "what_it_tests": "Score a worker answer and request corrections until accepted (VERDICT/SCORE/CRITERIA, score >= 8).",
     "underlying_api_call": "worker.respond + evaluator + correction chat.completions.create(...)",
     "knowledge_source": "Worker knowledge + explicit evaluation criteria.",
     "sample_command": r"python .\starter\phase_1\evaluation_agent.py",
     "example_prompt": "What is the capital of France?",
     "proves": "Worker/evaluator correction loop; final_response/evaluation/iterations; acceptance rule."},
    {"id": "routing", "file": "routing_agent.py", "agent": "RoutingAgent", "method": "route",
     "title": "Routing Agent",
     "what_it_tests": "Pick the best specialist by cosine similarity between the prompt and each role description, then run it.",
     "underlying_api_call": "client.embeddings.create(model='text-embedding-3-large', ...) for input + each description; cosine; func(prompt)",
     "knowledge_source": "Role descriptions; 'Sorry, no suitable agent could be selected.'; RoutingError on failure.",
     "sample_command": r"python .\starter\phase_1\routing_agent.py",
     "example_prompt": "Tell me about the history of Rome, Italy",
     "proves": "Semantic nearest-neighbor routing + last_selected_agent + routed execution."},
    {"id": "action-planning", "file": "action_planning_agent.py", "agent": "ActionPlanningAgent", "method": "extract_steps_from_prompt",
     "title": "Action Planning Agent",
     "what_it_tests": "Extract a clean, ordered list of requested steps from a prompt, using knowledge.",
     "underlying_api_call": "client.chat.completions.create(model='gpt-4.1-mini', messages=[system+knowledge,user], temperature=0)",
     "knowledge_source": "Supplied knowledge; only requested steps; strips bullets/numbering.",
     "sample_command": r"python .\starter\phase_1\action_planning_agent.py",
     "example_prompt": "One morning I wanted to have scrambled eggs",
     "proves": "Turning a goal into ordered steps; line-cleaning; only-requested-steps."},
]

PHASE2_SCRIPT = {
    "id": "phase2", "file": "agentic_workflow.py", "agent": "(Phase-2 orchestration)", "method": "main / run workflow",
    "title": "Phase 2 - Agentic Workflow",
    "what_it_tests": "Plan -> route -> generate -> evaluate -> assemble; consolidated project plan + failure summary.",
    "underlying_api_call": "Reuses ActionPlanningAgent + RoutingAgent + KnowledgeAugmentedPromptAgent + EvaluationAgent.",
    "knowledge_source": "Product-Spec-Email-Router.txt (read-only) + downstream artifacts.",
    "sample_command": r"python .\starter\phase_2\agentic_workflow.py --workflow-prompt \"...\"",
    "example_prompt": DEFAULT_WORKFLOW_PROMPT,
    "proves": "End-to-end reuse of Phase-1 agents into one reusable, resilient workflow.",
}

# --------------------------------------------------------------------------- #
# Environment / key handling (server-side only; never exposed).
# --------------------------------------------------------------------------- #
def _read_env_file() -> Dict[str, str]:
    """Read Src/.env READ-ONLY. Never output contents."""
    data: Dict[str, str] = {}
    try:
        from dotenv import dotenv_values
        if ENV_FILE.exists():
            for k, v in dotenv_values(ENV_FILE).items():
                if isinstance(k, str) and isinstance(v, str):
                    data[k] = v
    except Exception:
        return {}
    return data

def _has_api_key() -> bool:
    """Bool only. The key itself is never read for output, sent, printed, or logged."""
    k = os.environ.get("OPENAI_API_KEY") or _read_env_file().get("OPENAI_API_KEY")
    return bool(k and k.strip() and k.strip().lower() != "your_api_key_here")

def _base_url() -> str:
    return os.environ.get("OPENAI_BASE_URL") or _read_env_file().get("OPENAI_BASE_URL") or DEFAULT_BASE_URL

# --------------------------------------------------------------------------- #
# Subprocess runner - call existing scripts AS-IS, unmodified; no writes to Src.
# --------------------------------------------------------------------------- #
def _run_script(script_path: Path, extra_args: List[str], timeout: int = 600) -> Dict[str, Any]:
    if not script_path.exists():
        raise HTTPException(status_code=404, detail=f"Script not found: {script_path.name}")

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"     # no __pycache__ in Src
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["TMP"] = str(TMP_DIR)                # scratch/temp OUTSIDE Src
    env["TEMP"] = str(TMP_DIR)
    env["TMPDIR"] = str(TMP_DIR)
    # We inject NOTHING. The unmodified script reads Src/.env itself, server-side.
    # We never read the key to pass it, and never log it. `load_dotenv` only reads.

    cmd = [sys.executable, str(script_path), *extra_args]
    started = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=str(SCRATCH_DIR), env=env, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        returncode, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        returncode = 124
        out = exc.stdout
        err = exc.stderr
        stdout = out.decode("utf-8", "replace") if isinstance(out, (bytes, bytearray)) else (out or "")
        stderr = _scrub(f"Timed out after {timeout}s. " + (err.decode("utf-8", "replace") if isinstance(err, (bytes, bytearray)) else (err or "")))
    except Exception as exc:  # noqa: BLE001
        returncode, stdout, stderr = 1, "", _scrub(f"Failed to launch script: {exc}")
    duration = round(time.time() - started, 3)

    parts = []
    if stdout:
        parts.append(stdout)
    if stderr:
        parts.append(stderr if not stdout else ("\n" + stderr))
    output = "".join(parts)

    return {
        "returncode": returncode, "ok": returncode == 0,
        "stdout": stdout, "stderr": _scrub(stderr), "output": output,
        "duration_seconds": duration, "command": _scrub(" ".join(cmd)),
    }

def _persist_output(script_id: str, result: Dict[str, Any]) -> Dict[str, str]:
    """Write captured output to a WebUI-local file (NEVER Src); return its path."""
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", script_id)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    out_path = OUTPUTS_DIR / f"{safe}-{stamp}.txt"
    header = (
        "# WebUI saved output (educational prototype; NOT a production system)\n"
        f"# script_id: {script_id}\n# returncode: {result['returncode']}\n# duration_seconds: {result['duration_seconds']}\n"
        f"# command: {result['command']}\n# generated_utc: {datetime.now(timezone.utc).isoformat()}\n"
        "# note: produced by running the unmodified Src script; Src is read-only and unchanged\n# ---- output ----\n"
    )
    out_path.write_text(header + result["output"], encoding="utf-8")
    return {"output_file": str(out_path), "output_file_name": out_path.name}

# --------------------------------------------------------------------------- #
# Read-only source + assignment viewers (allowlist; .env excluded; no secrets).
# --------------------------------------------------------------------------- #
def _is_blocked_name(name: str) -> bool:
    n = name.lower()
    return n.startswith(".env") or n.endswith(".env") or n in {"secrets.json", "credentials.json"} or "__pycache__" in n

def _read_source(rel: str) -> str:
    base = SRC_ROOT.resolve()
    target = (base / rel).resolve()
    if not (str(target) == str(base) or str(target).startswith(str(base) + os.sep)):
        raise HTTPException(status_code=403, detail="Path escapes Src; read-only allowlist.")
    if _is_blocked_name(target.name):
        raise HTTPException(status_code=403, detail="Refusing to serve secrets/.env.")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Not found.")
    try:
        return target.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=_scrub(f"Could not read: {exc}"))

def _read_doc(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""

# --------------------------------------------------------------------------- #
# FastAPI app.
# --------------------------------------------------------------------------- #
app = FastAPI(
    title="Agentic Workflow Lab - WebUI (local educational prototype)",
    description="Local-only, NOT a production system. Calls your unmodified Src scripts read-only; returns written output. No offline mock.",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173", "http://127.0.0.1:4173", "http://localhost:4173"],
    allow_methods=["*"], allow_headers=["*"],
)

NOT_PRODUCTION_REMARK = (
    "Educational prototype - NOT a production system. Local-only, single-user, no auth, no database, "
    "no rate limiting, no guarantees. Reuses your unmodified Src scripts read-only; Src is unchanged. "
    "Your API key stays in Src/.env server-side and is never shown. Use Src's own runners for real/submission outputs."
)

class Phase2Request(BaseModel):
    workflow_prompt: Optional[str] = None

@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {"status": "ok", "srct_readonly": True, "src_exists": SRC_ROOT.exists()}

@app.get("/api/config")
def config() -> Dict[str, Any]:
    """NON-SECRET status only. Never returns the API key."""
    return {
        "has_api_key": _has_api_key(),
        "key_source": "Src/.env (read-only) or OPENAI_API_KEY env; never sent to browser; no WebUI .env needed",
        "base_url": _base_url(),
        "chat_model": CHAT_MODEL, "embedding_model": EMBEDDING_MODEL,
        "min_acceptance_score": MIN_ACCEPTANCE_SCORE, "evaluator_instructions": EVALUATOR_INSTRUCTIONS,
        "default_workflow_prompt": DEFAULT_WORKFLOW_PROMPT,
        "srct_readonly": True, "src_root": str(SRC_ROOT), "phase1_dir": str(PHASE1_DIR), "phase2_dir": str(PHASE2_DIR),
        "outputs_dir": str(OUTPUTS_DIR), "not_production_remark": NOT_PRODUCTION_REMARK, "runs_scripts_as_is": True,
    }

@app.get("/api/not-production")
def not_production() -> Dict[str, str]:
    return {"remark": NOT_PRODUCTION_REMARK}

@app.get("/api/scripts")
def scripts() -> Dict[str, Any]:
    phase1 = []
    for s in PHASE1_SCRIPTS:
        e = dict(s); e["phase"] = 1; e["path"] = str(PHASE1_DIR / s["file"]); e["exists"] = (PHASE1_DIR / s["file"]).exists()
        phase1.append(e)
    p2 = dict(PHASE2_SCRIPT); p2["phase"] = 2; p2["path"] = str(PHASE2_DIR / p2["file"]); p2["exists"] = (PHASE2_DIR / p2["file"]).exists()
    return {"phase1": phase1, "phase2": p2, "srct_readonly": True}

def _find_phase1(script_id: str) -> Dict[str, Any]:
    for s in PHASE1_SCRIPTS:
        if s["id"] == script_id or s["file"] == script_id:
            return s
    raise HTTPException(status_code=404, detail=f"Unknown Phase-1 script id: {script_id}")

@app.get("/api/scripts/{script_id}/source")
def script_source(script_id: str) -> Dict[str, Any]:
    if script_id in {"phase2", PHASE2_SCRIPT["file"]}:
        path = PHASE2_DIR / PHASE2_SCRIPT["file"]
    else:
        path = PHASE1_DIR / _find_phase1(script_id)["file"]
    return {"id": script_id, "path": str(path), "source": _read_source(str(path.relative_to(SRC_ROOT)))}

@app.post("/api/scripts/{script_id}/run")
def run_script(script_id: str) -> Dict[str, Any]:
    if script_id in {"phase2", PHASE2_SCRIPT["file"]}:
        return run_phase2(Phase2Request(workflow_prompt=None))
    meta = _find_phase1(script_id)
    script_path = PHASE1_DIR / meta["file"]
    result = _run_script(script_path, [])
    saved = _persist_output(meta["id"], result)
    return {
        "id": meta["id"], "title": meta["title"], "agent": meta["agent"], "method": meta["method"], "phase": 1,
        "what_it_tests": meta["what_it_tests"], "underlying_api_call": meta["underlying_api_call"],
        "script": str(script_path), "srct_readonly": True, **result, **saved, "not_production_remark": NOT_PRODUCTION_REMARK,
    }

@app.get("/api/phase2/default-prompt")
def phase2_default_prompt() -> Dict[str, str]:
    return {"default_workflow_prompt": DEFAULT_WORKFLOW_PROMPT}

@app.get("/api/phase2/spec")
def phase2_spec() -> Dict[str, str]:
    spec = PHASE2_DIR / "Product-Spec-Email-Router.txt"
    return {"path": str(spec), "text": _read_doc(spec)}

@app.post("/api/phase2/run")
def run_phase2(req: Optional[Phase2Request] = None) -> Dict[str, Any]:
    req = req or Phase2Request()
    script_path = PHASE2_DIR / PHASE2_SCRIPT["file"]
    args: List[str] = ["--workflow-prompt", req.workflow_prompt.strip()] if req.workflow_prompt and req.workflow_prompt.strip() else []
    result = _run_script(script_path, args)
    saved = _persist_output("phase2", result)
    out = result["output"]
    sections = {
        "consolidated_plan": _extract_between(out, "*** Consolidated Project Plan ***"),
        "user_stories": _section(out, "--- User Stories ---"),
        "product_features": _section(out, "--- Product Features ---"),
        "engineering_tasks": _section(out, "--- Engineering Tasks ---"),
        "failure_summary": _extract_between(out, "*** Failure Summary ***"),
    }
    return {
        "id": "phase2", "title": PHASE2_SCRIPT["title"], "phase": 2,
        "workflow_prompt": req.workflow_prompt.strip() if req.workflow_prompt and req.workflow_prompt.strip() else DEFAULT_WORKFLOW_PROMPT,
        "script": str(script_path), "srct_readonly": True, **result, **saved, "sections": sections,
        "not_production_remark": NOT_PRODUCTION_REMARK,
    }

def _extract_between(text: str, marker: str) -> str:
    return text.split(marker, 1)[1].strip() if marker in text else ""

def _section(text: str, header: str) -> str:
    if header not in text:
        return ""
    after = text.split(header, 1)[1]
    for nxt in ("--- User Stories ---", "--- Product Features ---", "--- Engineering Tasks ---", "*** Failure Summary ***"):
        if nxt != header and nxt in after:
            after = after.split(nxt, 1)[0]
    return after.strip()

@app.get("/api/outputs")
def list_outputs() -> Dict[str, Any]:
    files = sorted(OUTPUTS_DIR.glob("*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {"outputs_dir": str(OUTPUTS_DIR), "outputs": [
        {"name": p.name, "size": p.stat().st_size, "modified_utc": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()}
        for p in files]}

@app.get("/api/outputs/{name}", response_class=PlainTextResponse)
def read_output(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
    target = (OUTPUTS_DIR / safe).resolve()
    if not str(target).startswith(str(OUTPUTS_DIR.resolve()) + os.sep) or not target.exists():
        raise HTTPException(status_code=404, detail="Not found.")
    return target.read_text(encoding="utf-8", errors="replace")

@app.get("/api/source")
def source(path: str) -> Dict[str, str]:
    return {"path": path, "source": _read_source(path)}

@app.get("/api/assignment")
def assignment() -> Dict[str, Any]:
    docs: List[Dict[str, str]] = []
    extra = [
        (SRC_ROOT / "README.md", "Src README", "Project"),
        (SRC_ROOT / "project_overview.md", "project_overview", "Project"),
        (SRC_ROOT / "starter" / "README.md", "starter README", "Project"),
        (SRC_ROOT / "starter" / "reflection.md", "reflection.md", "Reflection"),
        (SRC_ROOT / "starter" / "implementation.md", "implementation.md", "Design record"),
        (SRC_ROOT / "starter" / "checklist.md", "checklist.md", "Checklist"),
        (SRC_ROOT / "starter" / "phase_1" / "README.md", "Phase 1 README", "Phase 1"),
        (SRC_ROOT / "starter" / "phase_2" / "README.md", "Phase 2 README", "Phase 2"),
        (PHASE2_DIR / "Product-Spec-Email-Router.txt", "Product-Spec-Email-Router.txt", "Product spec"),
    ]
    for path, title, group in extra:
        if path.exists():
            docs.append({"id": str(path.relative_to(PROJECT_ROOT)), "title": title, "group": group, "content": _read_doc(path)})
    return {"documents": docs, "srct_readonly": True}
