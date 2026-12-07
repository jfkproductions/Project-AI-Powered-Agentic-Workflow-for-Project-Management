# Agentic modeling diagrams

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

