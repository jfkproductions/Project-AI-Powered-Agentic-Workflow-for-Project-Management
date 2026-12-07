# Reflection

**Scope note.** This document is for the author's reflection on the agent
architecture. It is intentionally **excluded from the submission archive**
(see `Submission` allowlist; `reflection.md` is never packaged). It contains
no credentials and no generated outputs.

**In brief.** The workflow's strength is composition: seven single-purpose
agents, each independently testable, wired into plan → route → generate →
evaluate → assemble, with every artifact traceable to the role that produced
it. Its limitation is that both of its two judgement calls are soft — routing
is nearest-neighbour on embeddings, and acceptance is an LLM grading another
LLM, so neither guarantees correctness, and a rejected draft is still emitted
once the retry budget runs out. The single improvement proposed here is a
confidence-aware routing fallback with a near-tie re-ranker.

## 1. Strengths of the agent architecture

- **Small, single-responsibility agents.** Each class in
  `workflow_agents/base_agents.py` owns one job (direct prompting, persona,
  knowledge grounding, RAG retrieval, evaluation, routing, action planning).
  They compose cleanly and are independently testable with mocked clients.
- **Separation of concerns in Phase 2.** `agentic_workflow.py` separates
  planning (`_extract_workflow_steps`), routing (`RoutingAgent`), specialist
  execution (`_run_specialist` + `EvaluationAgent`), context propagation
  (`update_specialist_context`), resilience (`_process_workflow_step`),
  assembly (`assemble_project_plan`), and reporting (`print_failure_summary`).
  Large orchestration was split into documented helpers.
- **Deterministic, reproducible orchestration.** `temperature=0`, fixed
  models, a configurable workflow prompt, a preserved default three-stage
  Email Router plan, and fully mocked deterministic tests make behavior
  repeatable without live API access.
- **Traceable artifacts.** Generated user stories are passed downstream to
  the Program Manager and Development Engineer; features are passed to the
  Development Engineer; role metadata is stored separately from results; the
  consolidated plan assembles from all completed records, not just the last.
- **Role-specific quality bars.** The evaluator applies criteria tuned per
  role (Product Manager / Program Manager / Development Engineer) on top of
  structural requirements, with an explicit `VERDICT/SCORE/CRITERIA` contract
  and an acceptance threshold (score >= 8/10).
- **Resilience and safety by construction.** One reused OpenAI client per
  agent with bounded `timeout=60.0` / `max_retries=2`; per-step try/except;
  typed routing entries and workflow records; concise, credential-scrubbed
  errors; logging that never records secrets; recoverable failures do not
  crash the workflow; a failure summary is always emitted.
- **Faithful extensibility.** New workflow prompts are a first-class input;
  features-only, stories-only, and stories-plus-tasks prompts reuse the same
  routing and evaluation machinery without code changes.

## 2. Limitations of prompt routing and LLM evaluation

- **Prompt routing is semantic but shallow.** `RoutingAgent` picks the
  specialist with the highest cosine similarity between the step text and a
  one-line role description. Steps that mix responsibilities, or whose
  phrasing happens to embed closer to the wrong role, can be misrouted.
  There is no confidence threshold, no human tie-break, and no learning from
  past routing corrections. A step that fits no role still picks the nearest.
- **Embeddings are not a contract.** Routing quality depends on the embedding
  model and the exact role-description wording; small wording changes can
  shift routing. We mitigate by keeping role descriptions explicit, but the
  behavior is not guaranteed.
- **LLM evaluation is itself an LLM.** The evaluator can be over- or
  under-generous, inconsistent across runs, swayed by phrasing, or wrong
  about structure despite a strict `VERDICT/SCORE/CRITERIA` format. A high
  score is not proof of correctness. Criterion-by-criterion feedback improves
  auditability but does not make the judge infallible.
- **Score parsing is heuristic.** We accept a structured verdict only with a
  numeric `SCORE >= 8` and keep backward compatibility for plain `Yes`/`No`
  mocks. Malformed evaluator output that omits markers falls back to a
  conservative interpretation, which can occasionally reject a good response
  or require a retry.
- **Correction loops are bounded.** `max_interactions` caps retries; a
  stubborn worker plus a strict evaluator can exhaust interactions and emit
  the last (unaccepted) response with a warning rather than a guarantee.
- **Missing sections are warned, not filled.** When a requested/needed
  specialist produces nothing (or a step fails), assembly prints a clear
  warning and marks the section; it does not synthesize content, and
  downstream context may be thinner.
- **Alternate prompts intentionally produce fewer sections.** A features-only
  or stories-only prompt yields only the requested specialist output; the
  unrequested sections are empty with warnings. That is correct, but callers
  must not assume all three sections are always populated.

## 3. Observed live-run behavior

Observed with the real API endpoint (no credentials printed; `.env` untouched):

- **Phase 1 runner:** all seven standalone scripts exited 0 and produced
  marker-checked UTF-8 evidence; the evaluation script now shows
  `VERDICT` / `SCORE` / `CRITERIA` feedback and `final_response` /
  `evaluation` / `iterations` keys; routing printed `[Router] Best agent:`;
  action planning extracted clean steps; RAG wrote isolated chunk/embedding
  CSVs in a temporary directory. (`ALL PHASE 1 TESTS PASSED`.)
- **Phase 2 default prompt runner:** workflow completed; consolidated plan
  contained `*** Consolidated Project Plan ***`, `--- User Stories ---`,
  `--- Product Features ---`, `--- Engineering Tasks ---`; required labels
  present (`As a`/`I want`/`so that`, `Feature Name/Description/Key
  Functionality/User Benefit`, `Task ID/Task Title/Related User Story/
  Description/Acceptance Criteria/Estimated Effort/Dependencies`); no
  traceback; no evaluator non-acceptance warning; no missing-section warning.
  Observed counts **vary between live runs** (observed 10/4/11, 15/5/15, 10/6/10, and 15/5/9 in the latest run; `>= 3` is the enforced floor). (`PHASE 2 TEST PASSED`.)
- **Phase 2 features-only live prompt**
  (`--workflow-prompt "Define only the key product features for the Email
  Router."`): only the Program Manager specialist ran; output contained
  `Feature Name:`/`User Benefit:`; no user stories or engineering tasks were
  fabricated; the empty `--- User Stories ---` / `--- Engineering Tasks ---`
  sections printed a clear `No output was generated for this section.`
  warning; failure summary reported no failed steps; exit code 0; no
  traceback; key not emitted.
- **Failure resilience:** deterministic mocked negative-path tests simulate
  router (routing) failure, evaluator failure, and worker failure on a single
  step. The workflow records `{step, role, stage, error}`, prints a concise
  credential-free error, continues independent steps, preserves successful
  outputs, emits `*** Failure Summary ***`, returns cleanly, and emits no
  traceback. (Live injected faults were not required.)
- **Live vs. mocked:** live runs confirm prompts and structure; exact counts
  and wording vary run to run, so guarantees are verified with deterministic
  mocked tests, not by diffing live output.

## 4. One specific proposed improvement

**Add a routing fallback with confidence threshold and a disambiguation
re-ranker.**

Today `RoutingAgent.route()` always selects the single highest-cosine
specialist. The improvement: (1) require a minimum cosine score; (2) when the
top-two roles are within a small margin (near-tie), re-route with a compact
LLM re-ranker that sees the step text and both role descriptions and picks
one, or (3) if still uncertain, mark the step `needs_human_routing` and
continue other independent steps rather than silently choosing. A secondary
fallback routes an unroutable step to a safe default specialist and records a
routing note, while still preserving the `Sorry, no suitable agent could be
selected.` signal and never crashing. Role descriptions would also be
expanded with a few labeled example steps each to sharpen embeddings.

Constructor parameters, method names, the `last_selected_agent` contract, the
`RoutingEntry` shape, and output formats remain unchanged; the change is
internal to `RoutingAgent.route()` plus optional constructor-independent
constants.

## 5. How the improvement would be measured

- **Routing accuracy benchmark.** Build a fixed, labeled dataset of N step
  phrasings (e.g., 60-120 steps) spanning the three roles, including
  ambiguous/near-tie and out-of-scope cases. Measure **top-1 routing accuracy**
  before vs. after (target: no regression on clear cases; improvement on
  ambiguous cases), and **misroute rate** on the ambiguous subset.
- **Deterministic mocked tests.** Add mocked tests asserting: clear steps
  still route identically; near-tie steps invoke the re-ranker; below-threshold
  steps hit the fallback / `needs_human_routing`; `last_selected_agent` and
  `Sorry...` behavior preserved; no extra crashes.
- **End-to-end quality.** On a fixed product spec, compare consolidated-plan
  quality (evaluator score distribution, section completeness, story/feature/
  task counts, traceability) before vs. after, holding model and temperature
  constant. Track **failure-summary rate** and **recoverable-failure rate** to
  confirm no regression in resilience.
- **No-regression gate.** The full deterministic suite plus live Phase 1 /
  Phase 2 runners must still pass, and routing accuracy must improve on the
  ambiguous subset without reducing accuracy on the clear subset.

## 6. Exclusion from submission

`reflection.md` is documentation for the author and is **not** included in
`Submission/agentic_workflow_submission.zip`. The archive is rebuilt from an
explicit allowlist that omits this file, `implementation.md`, `checklist.md`,
README files, `Src/validation/`, `.env`, caches, virtual environments,
generated CSV files, and datasets.
