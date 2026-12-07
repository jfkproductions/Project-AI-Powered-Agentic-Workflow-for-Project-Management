# AI-Powered Agentic Workflow for Project Management

A reusable agentic workflow that turns a product specification into a planned
project: user stories, product features, and engineering tasks. The workflow
is piloted on InnovateNext Solutions' **Email Router** specification and is
general-purpose — any TPM prompt routed to the same specialist teams produces
the requested artifacts.

Two parts:

| Phase | Deliverable | Location |
| --- | --- | --- |
| 1 | Reusable agent library — seven agent classes | `starter/phase_1/workflow_agents/base_agents.py` |
| 2 | Orchestrated project-management workflow | `starter/phase_2/agentic_workflow.py` |

**Reflection:** [../reflection.md](../reflection.md) — strengths,
limitations, and one proposed improvement to the agent design. It is
documentation only and is excluded from the submission archive.

## What the workflow does

A TPM prompt is planned into steps, each step is routed to the most similar specialist team, every specialist draft is scored by its own evaluator and corrected until it passes, and the accepted artifacts are assembled into one consolidated plan.

**Diagrams:** [agentic modeling diagrams.md](../agentic%20modeling%20diagrams.md) - workflow flowchart, run sequence, C4 model, and architecture diagrams.

## Folder structure

```text
Project root/
├── README.md
├── reflection.md                      Reflection, documentation only, not in the archive
├── .gitignore
├── Src/
│   ├── README.md                      This file
│   ├── .env                           Local credentials, gitignored, never submitted
│   ├── .env.example                   Template for OPENAI_API_KEY and OPENAI_BASE_URL
│   ├── requirements.txt               pandas, openai, python-dotenv, numpy
│   ├── starter/
│   │   ├── README.md
│   │   ├── run_all_tests.ps1          Mocked checks plus both live phase runners
│   │   ├── phase_1/
│   │   │   ├── run_phase1_tests.ps1
│   │   │   ├── direct_prompt_agent.py
│   │   │   ├── augmented_prompt_agent.py
│   │   │   ├── knowledge_augmented_prompt_agent.py
│   │   │   ├── rag_knowledge_prompt_agent.py
│   │   │   ├── evaluation_agent.py
│   │   │   ├── routing_agent.py
│   │   │   ├── action_planning_agent.py
│   │   │   ├── outputs/               One saved terminal output per agent, plus summary
│   │   │   └── workflow_agents/
│   │   │       ├── __init__.py
│   │   │       └── base_agents.py     The seven agent classes
│   │   └── phase_2/
│   │       ├── run_phase2_tests.ps1
│   │       ├── agentic_workflow.py    The orchestrated workflow
│   │       ├── Product-Spec-Email-Router.txt
│   │       ├── outputs/               Consolidated plan run plus summary
│   │       └── workflow_agents/
│   │           ├── __init__.py
│   │           └── base_agents.py     Byte-identical copy of the phase_1 library
│   └── validation/                    Deterministic mocked tests, not in the archive
│       ├── README.md
│       ├── test_phase1_agents.py
│       ├── test_phase2_workflow.py
│       ├── test_rag_roundtrip.py
│       ├── test_evaluation_agent.py
│       ├── test_workflow_alternate_prompts.py
│       └── test_workflow_resilience.py
├── Bonus WebUI/                       Optional local-only testing UI
└── Submission/
    └── agentic_workflow_submission.zip  Allowlisted deliverables only
```

`phase_1` and `phase_2` each hold their own copy of `workflow_agents/base_agents.py`
so each phase runs standalone. The two files are kept byte-identical.

## Running it

```powershell
cd "C:\Pvt\Ai masters\Project-AI-Powered-Agentic-Workflow-for-Project-Management\Src"
Copy-Item .env.example .env       # then add your key
pip install -r requirements.txt

python .\starter\phase_2\agentic_workflow.py
python .\starter\phase_2\agentic_workflow.py --workflow-prompt "Define only the key product features for the Email Router."
```

Full suite, mocked checks first and then both live runners:

```powershell
powershell -ExecutionPolicy Bypass -File .\starter\run_all_tests.ps1
```

## Design notes

- **One responsibility per agent.** Each class in `base_agents.py` does one job
  and is independently testable with a mocked client.
- **Grounded generation.** Specialists answer only from supplied knowledge
  (persona, product spec, and upstream artifacts), never from free recall.
- **Evaluated output.** Every specialist response must pass its own evaluator
  (`VERDICT: YES` and `SCORE >= 8`) within a bounded retry budget.
- **Traceable downstream context.** Accepted stories are injected into the
  Program Manager and Development Engineer knowledge; accepted features are
  injected into the Development Engineer. The consolidated plan is assembled
  from all completed records, not just the last one.
- **Deterministic and resilient.** `temperature=0`, bounded timeouts and
  retries, per-step `try/except`, credential scrubbing, and a failure summary
  on every run. A failed step is skipped; independent steps still complete.

Known limitations and a proposed improvement are documented in
[../reflection.md](../reflection.md).
