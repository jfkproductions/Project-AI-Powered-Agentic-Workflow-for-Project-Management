# agentic_workflow.py
"""Run the Email Router technical project-management workflow.

A configurable workflow prompt is turned into action steps by the
Action Planning Agent, each step is routed to the best specialist, and the
results are assembled into a consolidated plan. Every workflow step is
wrapped in a controlled try/except: a routing, evaluation, or worker failure
is logged, recorded, and reported, other independent steps still run, and
successful outputs are preserved. No credentials are ever logged.

CLI examples:

    python agentic_workflow.py
    python agentic_workflow.py --workflow-prompt "Define only the key product features for the Email Router."
    python agentic_workflow.py --workflow-prompt "Define user stories only for the Email Router."
    python agentic_workflow.py --workflow-prompt "Define user stories and engineering tasks for the Email Router."
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence, TypedDict

from dotenv import load_dotenv

from workflow_agents.base_agents import (
    ActionPlanningAgent,
    EvaluationAgent,
    EvaluationError,
    EvaluationResult,
    KnowledgeAugmentedPromptAgent,
    RoutingAgent,
    RoutingEntry,
    RoutingError,
    WorkerAgentError,
    evaluation_is_accepted,
    quality_criteria_for_role,
)

logger = logging.getLogger("agentic_workflow")

PRODUCT_MANAGER_ROLE = "Product Manager"
PROGRAM_MANAGER_ROLE = "Program Manager"
DEVELOPMENT_ENGINEER_ROLE = "Development Engineer"
UNKNOWN_ROLE = "Unknown"

# Existing default three-stage Email Router plan. Preserved exactly.
DEFAULT_WORKFLOW_PROMPT = (
    "Produce a project plan with three steps only: "
    "1. Define user stories. "
    "2. Define product features. "
    "3. Define engineering tasks."
)

# Concise error printing cap; never includes credentials.
_MAX_ERROR_LENGTH = 500

# Secret scrubbing patterns applied to any error text before output.
_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.=]{8,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*\S+"),
)


class WorkflowRecord(TypedDict):
    """A successfully routed workflow step."""

    step: str
    role: str
    result: str


class StepFailure(TypedDict):
    """A recoverable failure recorded for one workflow step."""

    step: str
    role: str
    stage: str
    error: str


class BaseKnowledge(TypedDict):
    """Original knowledge strings retained for context re-injection."""

    program_manager: str
    development_engineer: str


class PlanningContext(TypedDict, total=False):
    """Artifacts produced earlier in the workflow for downstream steps."""

    user_stories: str
    product_features: str


class WorkflowAgents(TypedDict):
    """The constructed agent graph returned by build_workflow_agents()."""

    action_planning_agent: ActionPlanningAgent
    routing_agent: RoutingAgent
    product_manager_evaluation_agent: EvaluationAgent
    program_manager_evaluation_agent: EvaluationAgent
    development_engineer_evaluation_agent: EvaluationAgent
    product_manager_worker: KnowledgeAugmentedPromptAgent
    program_manager_worker: KnowledgeAugmentedPromptAgent
    development_engineer_worker: KnowledgeAugmentedPromptAgent
    base_knowledge: BaseKnowledge
    planning_context: PlanningContext


class WorkflowStepError(RuntimeError):
    """A recoverable failure inside one workflow step."""

    def __init__(self, message: str, role: str, stage: str):
        super().__init__(message)
        self.role = role
        self.stage = stage


def configure_logging(level: int = logging.WARNING) -> None:
    """Configure concise logging. Credentials are never logged.

    Logging is routed to stdout at WARNING level so noisy third-party HTTP
    INFO logs are silenced and recoverable runs emit no stderr. Concise
    per-step errors are still printed and logged; nothing logs credentials.
    """
    logging.basicConfig(
        level=level,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    for noisy in ("httpx", "httpx2", "httpcore", "openai", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def scrub_secrets(text: str, secrets: Sequence[str] = ()) -> str:
    """Remove credentials from text before printing or logging."""
    scrubbed = text
    for secret in secrets:
        if secret:
            scrubbed = scrubbed.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        scrubbed = pattern.sub("[REDACTED]", scrubbed)
    return scrubbed


def safe_error_message(exc: BaseException, secrets: Sequence[str] = ()) -> str:
    """Return a concise, credential-free error message."""
    message = f"{type(exc).__name__}: {exc}"
    message = scrub_secrets(message, secrets)
    message = message.replace("\n", " ").strip()
    if len(message) > _MAX_ERROR_LENGTH:
        message = message[:_MAX_ERROR_LENGTH] + "..."
    return message


def _classify_stage(exc: BaseException) -> str:
    """Classify a failure as routing, evaluation, worker, or workflow."""
    if isinstance(exc, RoutingError):
        return "routing"
    if isinstance(exc, WorkerAgentError):
        return "worker"
    if isinstance(exc, EvaluationError):
        return "evaluation"
    return "workflow"


def load_api_key() -> str:
    """Load the API key from the nearest .env file or the environment."""
    for env_path in (
        Path(__file__).with_name(".env"),
        Path(__file__).resolve().parents[1] / "phase_1" / ".env",
        Path(__file__).resolve().parents[2] / ".env",
    ):
        if env_path.exists():
            load_dotenv(env_path)
            break

    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise SystemExit("OPENAI_API_KEY is not set. Configure Src/.env first.")
    return openai_api_key


def load_product_spec() -> str:
    """Load the product specification relative to this script."""
    product_spec_path = Path(__file__).with_name("Product-Spec-Email-Router.txt")
    if not product_spec_path.exists():
        raise FileNotFoundError(f"Product specification not found: {product_spec_path}")
    return product_spec_path.read_text(encoding="utf-8")


def _build_product_manager_team(
    openai_api_key: str,
    product_spec: str,
) -> "tuple[KnowledgeAugmentedPromptAgent, EvaluationAgent]":
    """Create the Product Manager worker and its evaluator."""
    persona_product_manager = (
        "You are a Product Manager, you are responsible for defining the "
        "user stories for a product."
    )
    knowledge_product_manager = (
        "Stories are defined by writing sentences with a persona, an action, "
        "and a desired outcome. "
        "The sentences always start with: As a "
        "Write several stories for the product spec below, where the personas "
        "are the different users of the product. "
        "\n\nProduct specification:\n"
        f"{product_spec}"
    )
    worker = KnowledgeAugmentedPromptAgent(
        openai_api_key,
        persona_product_manager,
        knowledge_product_manager,
    )

    persona_eval = (
        "You are an evaluation agent that checks the answers of other worker agents"
    )
    evaluation_criteria = (
        "The answer should be stories that follow the following structure: "
        "As a [type of user], I want [an action or feature] so that "
        "[benefit/value].\n"
        "Quality criteria: " + quality_criteria_for_role(PRODUCT_MANAGER_ROLE)
    )
    evaluator = EvaluationAgent(
        openai_api_key=openai_api_key,
        persona=persona_eval,
        evaluation_criteria=evaluation_criteria,
        agent_to_evaluate=worker,
        max_interactions=10,
    )
    return worker, evaluator


def _build_program_manager_team(
    openai_api_key: str,
    product_spec: str,
) -> "tuple[KnowledgeAugmentedPromptAgent, EvaluationAgent, str]":
    """Create the Program Manager worker, evaluator, and base knowledge."""
    persona_program_manager = (
        "You are a Program Manager, you are responsible for defining the "
        "features for a product."
    )
    knowledge_program_manager = (
        "Features of a product are defined by organizing similar user stories "
        "into cohesive groups. Use the user stories supplied in the prompt and "
        "the product specification below. Each feature must use these exact "
        "labels: Feature Name, Description, Key Functionality, User Benefit."
        "\n\nProduct specification:\n"
        f"{product_spec}"
    )
    worker = KnowledgeAugmentedPromptAgent(
        openai_api_key,
        persona_program_manager,
        knowledge_program_manager,
    )

    persona_eval = (
        "You are an evaluation agent that checks the answers of other worker agents."
    )
    evaluation_criteria = (
        "The answer should be product features that follow the following structure: "
        "Feature Name: A clear, concise title that identifies the capability\n"
        "Description: A brief explanation of what the feature does and its purpose\n"
        "Key Functionality: The specific capabilities or actions the feature provides\n"
        "User Benefit: How this feature creates value for the user\n"
        "Quality criteria: " + quality_criteria_for_role(PROGRAM_MANAGER_ROLE)
    )
    evaluator = EvaluationAgent(
        openai_api_key=openai_api_key,
        persona=persona_eval,
        evaluation_criteria=evaluation_criteria,
        agent_to_evaluate=worker,
        max_interactions=10,
    )
    return worker, evaluator, knowledge_program_manager


def _build_development_engineer_team(
    openai_api_key: str,
    product_spec: str,
) -> "tuple[KnowledgeAugmentedPromptAgent, EvaluationAgent, str]":
    """Create the Development Engineer worker, evaluator, and base knowledge."""
    persona_dev_engineer = (
        "You are a Development Engineer, you are responsible for defining the "
        "development tasks for a product."
    )
    knowledge_dev_engineer = (
        "Development tasks are defined by identifying what needs to be built "
        "to implement each user story. Use the user stories and product "
        "features supplied in the prompt and the product specification below. "
        "Each task must use these exact labels: Task ID, Task Title, Related "
        "User Story, Description, Acceptance Criteria, Estimated Effort, "
        "Dependencies. Every Related User Story must quote one of the supplied "
        "user stories."
        "\n\nProduct specification:\n"
        f"{product_spec}"
    )
    worker = KnowledgeAugmentedPromptAgent(
        openai_api_key,
        persona_dev_engineer,
        knowledge_dev_engineer,
    )

    persona_eval = (
        "You are an evaluation agent that checks the answers of other worker agents."
    )
    evaluation_criteria = (
        "The answer should be tasks following this exact structure: "
        "Task ID: A unique identifier for tracking purposes\n"
        "Task Title: Brief description of the specific development work\n"
        "Related User Story: Reference to the parent user story\n"
        "Description: Detailed explanation of the technical work required\n"
        "Acceptance Criteria: Specific requirements that must be met for completion\n"
        "Estimated Effort: Time or complexity estimation\n"
        "Dependencies: Any tasks that must be completed first\n"
        "Quality criteria: " + quality_criteria_for_role(DEVELOPMENT_ENGINEER_ROLE)
    )
    evaluator = EvaluationAgent(
        openai_api_key=openai_api_key,
        persona=persona_eval,
        evaluation_criteria=evaluation_criteria,
        agent_to_evaluate=worker,
        max_interactions=10,
    )
    return worker, evaluator, knowledge_dev_engineer


def _final_response_or_warning(result: EvaluationResult, role: str) -> str:
    """Return the worker's final response, warning if evaluation rejected it."""
    evaluation = str(result.get("evaluation", ""))
    if not evaluation_is_accepted(evaluation):
        print(
            f"Warning: the {role} evaluation did not accept the response "
            f"after {result.get('iterations', 0)} interaction(s)."
        )
    return str(result.get("final_response", ""))


def _run_specialist(role: str, evaluation_agent: EvaluationAgent, query: str) -> str:
    """Call a specialist evaluation pipeline, preserving failure context."""
    try:
        result = evaluation_agent.evaluate(query)
    except (WorkerAgentError, EvaluationError):
        raise
    except Exception as exc:  # noqa: BLE001 - re-raised as evaluation failure
        raise EvaluationError(f"{role} evaluation failed: {exc}") from exc
    return _final_response_or_warning(result, role)


def build_workflow_agents(
    openai_api_key: str,
    product_spec: str,
) -> WorkflowAgents:
    """Create the planner, specialist workers, evaluators, and router."""
    knowledge_action_planning = (
        "Stories are defined from a product spec by identifying a "
        "persona, an action, and a desired outcome for each story. "
        "Each story represents a specific functionality of the product "
        "described in the specification. \n"
        "Features are defined by grouping related user stories. \n"
        "Tasks are defined for each story and represent the engineering "
        "work required to develop the product. \n"
        "A development Plan for a product contains all these components. \n"
        "Only extract the stages the user requests; a features-only request "
        "produces only the features step, and stories-only or "
        "stories-plus-tasks requests produce only those steps."
    )
    action_planning_agent = ActionPlanningAgent(
        openai_api_key,
        knowledge_action_planning,
    )

    product_manager_worker, product_manager_evaluation_agent = _build_product_manager_team(
        openai_api_key, product_spec
    )
    (
        program_manager_worker,
        program_manager_evaluation_agent,
        knowledge_program_manager,
    ) = _build_program_manager_team(openai_api_key, product_spec)
    (
        development_engineer_worker,
        development_engineer_evaluation_agent,
        knowledge_dev_engineer,
    ) = _build_development_engineer_team(openai_api_key, product_spec)

    def product_manager_support_function(query: str) -> str:
        return _run_specialist(
            PRODUCT_MANAGER_ROLE, product_manager_evaluation_agent, query
        )

    def program_manager_support_function(query: str) -> str:
        return _run_specialist(
            PROGRAM_MANAGER_ROLE, program_manager_evaluation_agent, query
        )

    def development_engineer_support_function(query: str) -> str:
        return _run_specialist(
            DEVELOPMENT_ENGINEER_ROLE, development_engineer_evaluation_agent, query
        )

    routing_agent = RoutingAgent(openai_api_key, [])
    routing_entries: List[RoutingEntry] = [
        {
            "name": PRODUCT_MANAGER_ROLE,
            "description": (
                "Responsible for defining product personas and user stories "
                "only. Does not define features or tasks. Does not group stories."
            ),
            "func": product_manager_support_function,
        },
        {
            "name": PROGRAM_MANAGER_ROLE,
            "description": (
                "Responsible for defining product features by grouping related "
                "user stories into cohesive groups. Does not define user stories "
                "or engineering tasks."
            ),
            "func": program_manager_support_function,
        },
        {
            "name": DEVELOPMENT_ENGINEER_ROLE,
            "description": (
                "Responsible for defining detailed engineering tasks, acceptance "
                "criteria, effort estimates, and dependencies. Does not define "
                "user stories or product features."
            ),
            "func": development_engineer_support_function,
        },
    ]
    routing_agent.agents = routing_entries

    return {
        "action_planning_agent": action_planning_agent,
        "routing_agent": routing_agent,
        "product_manager_evaluation_agent": product_manager_evaluation_agent,
        "program_manager_evaluation_agent": program_manager_evaluation_agent,
        "development_engineer_evaluation_agent": development_engineer_evaluation_agent,
        "product_manager_worker": product_manager_worker,
        "program_manager_worker": program_manager_worker,
        "development_engineer_worker": development_engineer_worker,
        "base_knowledge": {
            "program_manager": knowledge_program_manager,
            "development_engineer": knowledge_dev_engineer,
        },
        "planning_context": {},
    }


def update_specialist_context(
    role: str,
    result: str,
    workflow_agents: WorkflowAgents,
) -> None:
    """Give downstream specialists the artifacts produced before their step."""
    context = workflow_agents["planning_context"]
    base_knowledge = workflow_agents["base_knowledge"]
    program_manager_worker = workflow_agents["program_manager_worker"]
    development_engineer_worker = workflow_agents["development_engineer_worker"]

    if role == PRODUCT_MANAGER_ROLE:
        context["user_stories"] = result
        story_context = f"\n\nUser stories from the Product Manager:\n{result}"
        program_manager_worker.knowledge = (
            base_knowledge["program_manager"] + story_context
        )
        development_engineer_worker.knowledge = (
            base_knowledge["development_engineer"] + story_context
        )

    if role == PROGRAM_MANAGER_ROLE:
        context["product_features"] = result
        feature_context = f"\n\nProduct features from the Program Manager:\n{result}"
        development_engineer_worker.knowledge = (
            base_knowledge["development_engineer"]
            + (
                f"\n\nUser stories from the Product Manager:\n"
                f"{context['user_stories']}"
                if context.get("user_stories")
                else ""
            )
            + feature_context
        )


def warn_if_missing_plan_sections(records: List[WorkflowRecord]) -> List[str]:
    """Warn when a required specialist produced no routed output.

    Returns the list of missing role names. Never raises.
    """
    required_roles = (
        PRODUCT_MANAGER_ROLE,
        PROGRAM_MANAGER_ROLE,
        DEVELOPMENT_ENGINEER_ROLE,
    )
    missing_roles = [
        role
        for role in required_roles
        if not any(
            record["role"] == role and str(record.get("result", "")).strip()
            for record in records
        )
    ]
    if missing_roles:
        print(
            "Warning: the workflow did not produce output for these roles: "
            + ", ".join(missing_roles)
        )
    return missing_roles


def assemble_project_plan(records: List[WorkflowRecord]) -> str:
    """Print one plan with all generated sections; never crash on missing ones.

    Missing sections produce a clear warning line. Returns the assembled
    plan text in addition to printing it.
    """
    section_roles = (
        ("User Stories", PRODUCT_MANAGER_ROLE),
        ("Product Features", PROGRAM_MANAGER_ROLE),
        ("Engineering Tasks", DEVELOPMENT_ENGINEER_ROLE),
    )

    lines: List[str] = ["\n*** Consolidated Project Plan ***\n"]
    print("\n*** Consolidated Project Plan ***\n")
    for section_name, role_name in section_roles:
        print(f"--- {section_name} ---")
        lines.append(f"--- {section_name} ---")
        matching_records = [
            record for record in records if record["role"] == role_name
        ]
        if not matching_records or not any(
            str(record.get("result", "")).strip() for record in matching_records
        ):
            warning = "No output was generated for this section."
            print(warning)
            lines.append(warning)
        for record in matching_records:
            result = str(record.get("result", ""))
            if result.strip():
                print(result)
                print()
                lines.append(result)
                lines.append("")
        print()
        lines.append("")

    return "\n".join(lines)


def print_failure_summary(failures: List[StepFailure]) -> None:
    """Print a concise end-of-run summary of recoverable step failures."""
    print("\n*** Failure Summary ***\n")
    if not failures:
        print("No failed steps; all workflow steps completed.")
        return
    print(f"{len(failures)} workflow step(s) failed and were skipped:")
    for failure in failures:
        print(
            f"- role={failure['role']} stage={failure['stage']} "
            f"step={failure['step']!r} error={failure['error']}"
        )
    print("\nSuccessful outputs above are preserved; failed sections are marked.")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Run the Email Router technical project-management workflow."
    )
    parser.add_argument(
        "--workflow-prompt",
        default=DEFAULT_WORKFLOW_PROMPT,
        help=(
            "Workflow prompt turned into action steps. Default preserves the "
            "three-stage Email Router plan (user stories, product features, "
            "engineering tasks). Alternate prompts such as features-only or "
            "stories-only are supported."
        ),
    )
    return parser.parse_args(argv)


def _extract_workflow_steps(
    action_planning_agent: ActionPlanningAgent,
    workflow_prompt: str,
    secrets: Sequence[str] = (),
) -> List[str]:
    """Extract and clean workflow steps; require at least one step."""
    print("\nDefining workflow steps from the workflow prompt")
    try:
        workflow_steps = action_planning_agent.extract_steps_from_prompt(workflow_prompt)
    except Exception as exc:  # noqa: BLE001 - converted to concise RuntimeError
        message = safe_error_message(exc, secrets)
        logger.error("Action planning failed: %s", message)
        raise RuntimeError(f"Action Planning Agent failed: {message}") from exc

    workflow_steps = [step for step in workflow_steps if step.strip()]

    if not workflow_steps:
        raise RuntimeError("The Action Planning Agent returned no workflow steps.")

    print("Workflow steps:")
    for step_number, step in enumerate(workflow_steps, start=1):
        print(f"{step_number}. {step}")
    return workflow_steps


def _process_workflow_step(
    step_number: int,
    step: str,
    routing_agent: RoutingAgent,
    workflow_agents: WorkflowAgents,
    secrets: Sequence[str] = (),
) -> "tuple[Optional[WorkflowRecord], Optional[StepFailure]]":
    """Process one workflow step inside a controlled try/except block.

    Returns (record, failure): exactly one is None. A routing, evaluation,
    or worker failure is recorded with the failed role and step, a concise
    credential-free error is printed and logged, and no exception escapes.
    """
    print(f"\n--- Processing workflow step {step_number} ---")
    print(f"Current step:\n{step}")

    try:
        result = routing_agent.route(step)

        selected_agent = routing_agent.last_selected_agent
        selected_role = (
            selected_agent["name"] if selected_agent is not None else UNKNOWN_ROLE
        )

        # Routing produced no specialist (e.g. sorry-string fallback).
        if selected_agent is None:
            raise RoutingError(
                f"No suitable agent could be selected for step {step_number}."
            )

        record: WorkflowRecord = {
            "step": step,
            "role": selected_role,
            "result": result,
        }
        update_specialist_context(selected_role, result, workflow_agents)

        print(f"Result from {selected_role}:\n{result}")
        return record, None

    except Exception as exc:  # noqa: BLE001 - recoverable per-step failure
        selected_agent = routing_agent.last_selected_agent
        role = (
            selected_agent["name"]
            if selected_agent is not None
            else UNKNOWN_ROLE
        )
        if isinstance(exc, WorkflowStepError) and exc.role != UNKNOWN_ROLE:
            role = exc.role
        stage = _classify_stage(exc)
        message = safe_error_message(exc, secrets)
        failure: StepFailure = {
            "step": step,
            "role": role,
            "stage": stage,
            "error": message,
        }
        print(
            f"Step {step_number} failed (role={role}, stage={stage}): {message}"
        )
        logger.error(
            "Workflow step %d failed role=%s stage=%s: %s",
            step_number,
            role,
            stage,
            message,
        )
        return None, failure


def run_workflow(
    workflow_prompt: str,
    workflow_agents: WorkflowAgents,
    secrets: Sequence[str] = (),
) -> "tuple[List[WorkflowRecord], List[StepFailure]]":
    """Run all workflow steps, collecting successes and recoverable failures."""
    action_planning_agent = workflow_agents["action_planning_agent"]
    routing_agent = workflow_agents["routing_agent"]

    print("\n*** Workflow execution started ***\n")
    print(f"Task to complete in this workflow, workflow prompt = {workflow_prompt}")

    workflow_steps = _extract_workflow_steps(action_planning_agent, workflow_prompt, secrets)

    completed_records: List[WorkflowRecord] = []
    # `completed_steps` mirrors the original list of routed results appended
    # per step; preserved alongside structured records for compatibility.
    completed_steps: List[str] = []
    failed_steps: List[StepFailure] = []

    for step_number, step in enumerate(workflow_steps, start=1):
        record, failure = _process_workflow_step(
            step_number, step, routing_agent, workflow_agents, secrets
        )
        if record is not None:
            completed_records.append(record)
            completed_steps.append(record["result"])
        if failure is not None:
            failed_steps.append(failure)

    print(f"\nCompleted steps: {len(completed_steps)}")
    return completed_records, failed_steps


def main(argv: Optional[Sequence[str]] = None) -> None:
    """Execute the complete project-management workflow."""
    args = parse_args(argv)
    configure_logging()

    openai_api_key = load_api_key()
    secrets = [openai_api_key]
    product_spec = load_product_spec()
    workflow_agents = build_workflow_agents(openai_api_key, product_spec)

    workflow_prompt = args.workflow_prompt or DEFAULT_WORKFLOW_PROMPT

    completed_records, failed_steps = run_workflow(
        workflow_prompt, workflow_agents, secrets
    )

    warn_if_missing_plan_sections(completed_records)
    assemble_project_plan(completed_records)
    print_failure_summary(failed_steps)


if __name__ == "__main__":
    main()
