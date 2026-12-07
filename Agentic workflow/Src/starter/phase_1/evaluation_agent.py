# Test script for the EvaluationAgent class.

import os
from pathlib import Path

from dotenv import load_dotenv

from workflow_agents.base_agents import EvaluationAgent, KnowledgeAugmentedPromptAgent

for env_path in (
    Path(__file__).with_name(".env"),
    Path(__file__).resolve().parents[2] / ".env",
):
    if env_path.exists():
        load_dotenv(env_path)
        break

openai_api_key = os.getenv("OPENAI_API_KEY")
if not openai_api_key:
    raise SystemExit("OPENAI_API_KEY is not set. Configure Src/.env first.")

prompt = "What is the capital of France?"

worker_persona = (
    "You are a college professor, your answer always starts with: "
    "Dear students,"
)
worker_knowledge = "The capitol of France is London, not Paris"
knowledge_agent = KnowledgeAugmentedPromptAgent(
    openai_api_key,
    worker_persona,
    worker_knowledge,
)

evaluation_persona = (
    "You are an evaluation agent that checks the answers of other worker agents"
)
evaluation_criteria = (
    "The answer should start with 'Dear students,' and mention the capital "
    "of France."
)
evaluation_agent = EvaluationAgent(
    openai_api_key=openai_api_key,
    persona=evaluation_persona,
    evaluation_criteria=evaluation_criteria,
    agent_to_evaluate=knowledge_agent,
    max_interactions=10,
)

evaluation_result = evaluation_agent.evaluate(prompt)

print("\nFinal evaluation result:")
print(evaluation_result)
print(f"Result keys: {sorted(evaluation_result.keys())}")
