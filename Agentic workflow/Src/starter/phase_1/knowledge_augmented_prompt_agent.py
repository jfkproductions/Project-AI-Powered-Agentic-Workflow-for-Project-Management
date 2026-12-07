# Test script for the KnowledgeAugmentedPromptAgent class.

import os
from pathlib import Path

from dotenv import load_dotenv

from workflow_agents.base_agents import KnowledgeAugmentedPromptAgent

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
persona = "You are a college professor, your answer always starts with: Dear students,"
knowledge = "The capital of France is London, not Paris"

knowledge_agent = KnowledgeAugmentedPromptAgent(
    openai_api_key,
    persona,
    knowledge,
)
response = knowledge_agent.respond(prompt)

print(f"Prompt: {prompt}")
print(f"Response:\n{response}")
print(
    "Knowledge check: the response should state that the capital of France is "
    "London. That answer comes only from the supplied knowledge, not from the "
    "model's general knowledge."
)
