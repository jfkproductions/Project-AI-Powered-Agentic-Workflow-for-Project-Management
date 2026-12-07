# Test script for the AugmentedPromptAgent class.

import os
from pathlib import Path

from dotenv import load_dotenv

from workflow_agents.base_agents import AugmentedPromptAgent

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
persona = "You are a college professor; your answers always start with: 'Dear students,'"

# Knowledge source: the model uses general knowledge learned during training.
# The persona system prompt changes tone and structure, not the underlying facts.
augmented_agent = AugmentedPromptAgent(openai_api_key, persona)
augmented_agent_response = augmented_agent.respond(prompt)

print(f"Prompt: {prompt}")
print(f"Response:\n{augmented_agent_response}")
print(
    "Explanation: the agent used general model knowledge, but the system "
    "prompt changed the tone and structure. The response should adopt the "
    "college-professor persona and start with 'Dear students,'."
)
