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

**Reflection:** [starter/reflection.md](starter/reflection.md) — strengths,
limitations, and one proposed improvement to the agent design. It is
documentation only and is excluded from the submission archive.

## What the workflow does

A TPM prompt is planned into steps, each step is routed to the most similar
specialist team, every specialist draft is scored by its own evaluator and
corrected until it passes, and the accepted artifacts are assembled into one
consolidated plan.

```mermaid
flowchart TD
    A["Workflow prompt<br/>--workflow-prompt"] --> B["ActionPlanningAgent<br/>extract_steps_from_prompt"]
    B --> C{"Steps returned?"}
    C -- "none" --> X["RuntimeError<br/>no workflow steps"]
    C -- "yes" --> D["Take next step"]
    D --> E["RoutingAgent<br/>cosine similarity over role descriptions"]
    E --> F{"Specialist selected?"}
    F -- "no" --> G["Record routing failure<br/>skip step"]
    F -- "yes" --> H["Specialist worker drafts artifact"]
    H --> I["EvaluationAgent<br/>VERDICT / SCORE / CRITERIA"]
    I --> J{"VERDICT YES<br/>and SCORE >= 8?"}
    J -- "no, iterations left" --> K["Correction instructions"] --> H
    J -- "no, budget spent" --> M["Keep last draft + warning"]
    J -- "yes" --> N["Accepted result"]
    N --> O["update_specialist_context<br/>stories and features flow downstream"]
    M --> O
    O --> P{"More steps?"}
    G --> P
    P -- "yes" --> D
    P -- "no" --> Q["assemble_project_plan<br/>one consolidated plan"]
    Q --> R["warn_if_missing_plan_sections"]
    R --> S["print_failure_summary"]
```

## How a run unfolds

```mermaid
sequenceDiagram
    autonumber
    actor TPM
    participant CLI as agentic_workflow.py
    participant AP as ActionPlanningAgent
    participant RT as RoutingAgent
    participant W as Specialist worker
    participant EV as EvaluationAgent
    participant LLM as OpenAI-compatible API

    TPM->>CLI: workflow prompt + Product-Spec-Email-Router.txt
    CLI->>AP: extract_steps_from_prompt
    AP->>LLM: chat completion, temperature 0
    LLM-->>AP: listed steps
    AP-->>CLI: List of steps

    loop every step
        CLI->>RT: route(step)
        RT->>LLM: embed step and each role description
        LLM-->>RT: vectors
        RT->>RT: pick highest cosine similarity
        RT->>EV: specialist support function
        loop until accepted or max_interactions
            EV->>W: respond(prompt)
            W->>LLM: chat completion, knowledge-grounded
            LLM-->>W: draft artifact
            W-->>EV: draft
            EV->>LLM: judge against role criteria
            LLM-->>EV: VERDICT / SCORE / CRITERIA
            alt accepted
                EV-->>RT: final_response
            else rejected
                EV->>LLM: request correction instructions
                LLM-->>EV: fixes
                EV->>W: retry with fixes
            end
        end
        RT-->>CLI: result plus last_selected_agent
        CLI->>CLI: update_specialist_context
    end

    CLI->>CLI: assemble_project_plan
    CLI-->>TPM: consolidated plan + failure summary
```

## C4 model

**Brief description.** The app is a single Python workflow driven from the
command line. One entry-point script (`agentic_workflow.py`) owns orchestration
and holds no prompting logic; the prompting logic lives in a separate library
of seven small agent classes (`workflow_agents/base_agents.py`). The only
external dependency is an OpenAI-compatible API, used for both chat completions
and embeddings. Input is a plain-text product specification plus a workflow
prompt; output is one consolidated project plan printed to stdout and captured
as text evidence. There is no database, no server, and no UI — state lives in
memory for the duration of a run, plus the `.env` file for credentials. That
small footprint is deliberate: the whole thing is meant to be re-runnable by a
TPM and readable by a reviewer.

### Level 1 — System context

```mermaid
C4Context
    title System context - Agentic Workflow for Technical Project Management

    Person(tpm, "Technical Program Manager", "Supplies the product idea or workflow prompt and reviews the plan")

    System(workflow, "Agentic Workflow for Project Management", "Plans, routes, generates and evaluates project artifacts from a product specification")

    System_Ext(llm, "OpenAI-compatible LLM API", "Chat completions and embeddings, default endpoint openai.vocareum.com")
    System_Ext(spec, "Product Specification", "Product-Spec-Email-Router.txt and future specs")

    Rel(tpm, workflow, "Runs with a workflow prompt", "PowerShell or CLI")
    Rel(workflow, spec, "Reads as grounding knowledge", "UTF-8 text")
    Rel(workflow, llm, "Plans, generates, embeds, evaluates", "HTTPS")
```

### Level 2 — Containers

```mermaid
C4Container
    title Container view - Agentic Workflow for Project Management

    Person(tpm, "Technical Program Manager", "Runs the workflow and reviews output")

    System_Boundary(app, "Agentic Workflow") {
        Container(cli, "agentic_workflow.py", "Python 3.11+ script", "Orchestrates planning, routing, specialist execution, context propagation and plan assembly, prints the plan")
        Container(lib, "workflow_agents/base_agents.py", "Python package", "Seven agent classes: direct, augmented, knowledge, RAG, evaluation, routing, action planning")
        Container(spec, "Product-Spec-Email-Router.txt", "UTF-8 text", "Pilot product specification injected as agent knowledge")
        ContainerDb(outputs, "outputs/", "Text artifacts", "Saved terminal evidence, written by the PowerShell runners")
    }

    Container_Ext(llm, "OpenAI-compatible API", "HTTPS", "Chat completions, gpt-4.1-mini, and embeddings, text-embedding-3-large")
    ContainerDb_Ext(env, ".env", "Environment file", "OPENAI_API_KEY and optional OPENAI_BASE_URL, never committed")
    Container_Ext(runner, "PowerShell runners", "PowerShell", "run_all_tests.ps1, run_phase1_tests.ps1, run_phase2_tests.ps1 capture stdout as evidence")

    Rel(tpm, cli, "Runs")
    Rel(tpm, runner, "Runs the test suite")
    Rel(runner, cli, "Invokes and captures output")
    Rel(cli, lib, "Instantiates and calls")
    Rel(cli, spec, "Loads on startup")
    Rel(lib, llm, "Sends prompts and embedding requests")
    Rel(cli, env, "Reads credentials")
    Rel(runner, outputs, "Writes run evidence")
    Rel(tpm, outputs, "Reads consolidated plan")
```

## Folder structure

```text
Agentic workflow/
├── Docs/                              Course briefs and the agent implementation guide
├── Submission/
│   └── agentic_workflow_submission.zip  Allowlisted deliverables only
└── Src/
    ├── README.md                      This file
    ├── .env                           Local credentials, gitignored, never submitted
    ├── .env.example                   Template for OPENAI_API_KEY and OPENAI_BASE_URL
    ├── requirements.txt               pandas, openai, python-dotenv, numpy
    ├── project_overview.md
    ├── starter/
    │   ├── README.md
    │   ├── reflection.md              Reflection, documentation only, not in the archive
    │   ├── implementation.md          Architecture and design record
    │   ├── checklist.md               Delivery and audit checklist
    │   ├── run_all_tests.ps1          Mocked checks plus both live phase runners
    │   ├── phase_1/
    │   │   ├── README.md
    │   │   ├── implementation.md
    │   │   ├── run_phase1_tests.ps1
    │   │   ├── direct_prompt_agent.py
    │   │   ├── augmented_prompt_agent.py
    │   │   ├── knowledge_augmented_prompt_agent.py
    │   │   ├── rag_knowledge_prompt_agent.py
    │   │   ├── evaluation_agent.py
    │   │   ├── routing_agent.py
    │   │   ├── action_planning_agent.py
    │   │   ├── outputs/               One saved terminal output per agent, plus summary
    │   │   └── workflow_agents/
    │   │       ├── __init__.py
    │   │       └── base_agents.py     The seven agent classes
    │   └── phase_2/
    │       ├── README.md
    │       ├── implementation.md
    │       ├── run_phase2_tests.ps1
    │       ├── agentic_workflow.py    The orchestrated workflow
    │       ├── Product-Spec-Email-Router.txt
    │       ├── outputs/               Consolidated plan run plus summary
    │       └── workflow_agents/
    │           ├── __init__.py
    │           └── base_agents.py     Byte-identical copy of the phase_1 library
    └── validation/                    Deterministic mocked tests, not in the archive
        ├── README.md
        ├── test_phase1_agents.py
        ├── test_phase2_workflow.py
        ├── test_rag_roundtrip.py
        ├── test_evaluation_agent.py
        ├── test_workflow_alternate_prompts.py
        └── test_workflow_resilience.py
```

`phase_1` and `phase_2` each hold their own copy of `workflow_agents/base_agents.py`
so each phase runs standalone. The two files are kept byte-identical.

## Running it

```powershell
cd "C:\Pvt\Ai masters\Project\Agentic workflow\Src"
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
[starter/reflection.md](starter/reflection.md).
