// Educational framing for a university assignment. Read-only guidance; no secrets.
export const NOT_PRODUCTION =
  "Educational prototype — NOT a production system. Local-only, single-user, no auth, no database, no rate limiting, no guarantees. Reuses your unmodified Src scripts read-only; Src is unchanged. Your API key stays in Src/.env server-side and is never shown. No offline mock. Use Src's own runners for real/submission outputs.";

export const WHAT_THIS_PROVES = [
  "Prove we can run it: the API runs your seven Phase-1 scripts and Phase-2 workflow UNMODIFIED and returns what they print.",
  "Can test our calls: one Run per script; Phase-2 with a custom --workflow-prompt; saved written output files; read-only source; no offline mock.",
  "Reuses the code: nothing in Src is edited; Src still works and stays byte-for-byte unchanged.",
];

export const ARCHITECTURE = `Agentic Workflow Lab (WebUI) — local-only educational prototype (NOT production)

Frontend (React + Vite + TS + Tailwind, http://127.0.0.1:5173)
   |
   |  fetch JSON  (no secrets sent to browser)
   v
Backend (FastAPI, http://127.0.0.1:8000)
   |
   |  subprocess:  python <Src script>.py      <-- called AS-IS, unmodified
   |    cwd = WebUI/.runtime/scratch           <-- NOT Src
   |    PYTHONDONTWRITEBYTECODE=1              <-- no __pycache__ in Src
   |    capture stdout + stderr
   |    write output -> WebUI/.runtime/outputs/<id>-<ts>.txt   <-- NOT Src
   |    return { returncode, output, output_file }
   v
Src (READ-ONLY, unchanged)
   starter/phase_1/*.py   (7 scripts)
   starter/phase_1/workflow_agents/base_agents.py   (7 agent classes)
   starter/phase_2/agentic_workflow.py              (orchestration)
   starter/phase_2/Product-Spec-Email-Router.txt
   .env   (read-only; OPENAI_API_KEY + optional OPENAI_BASE_URL; never shown)
   v
OpenAI-compatible LLM API   (real, key from Src/.env, server-side)
   chat: gpt-4.1-mini, temperature=0   |   embeddings: text-embedding-3-large`;

export const GLOSSARY: { term: string; def: string }[] = [
  { term: "DirectPromptAgent", def: "Sends a user prompt to the model with no system prompt and no external knowledge." },
  { term: "AugmentedPromptAgent", def: "Adds a system 'persona' prompt; changes tone/structure, not underlying facts." },
  { term: "KnowledgeAugmentedPromptAgent", def: "Answers ONLY from explicit knowledge supplied at construction; ignores model memory." },
  { term: "RAGKnowledgePromptAgent", def: "Retrieval-Augmented Generation: chunk text, embed chunks, answer from the most similar chunk (cosine)." },
  { term: "EvaluationAgent", def: "Scores a worker answer (VERDICT YES/NO, SCORE 0-10, CRITERIA) and requests corrections until accepted (score >= 8) or budget ends." },
  { term: "RoutingAgent", def: "Picks the best specialist by cosine similarity between prompt and role descriptions, then runs it." },
  { term: "ActionPlanningAgent", def: "Extracts a clean ordered list of requested steps from a prompt, using knowledge; only requested steps." },
  { term: "Consolidated plan", def: "Phase-2 output: user stories + product features + engineering tasks assembled from all completed records." },
  { term: "Failure summary", def: "Phase-2 always emits recoverable per-step failures; independent steps still complete." },
];
