# Test script for the DirectPromptAgent class.

import os
from pathlib import Path

from dotenv import load_dotenv

from workflow_agents.base_agents import DirectPromptAgent

# Load the nearest .env file. The repository stores it in Src/.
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

prompt = "What is the Capital of France?"
direct_agent = DirectPromptAgent(openai_api_key)
direct_agent_response = direct_agent.respond(prompt)

print(f"Prompt: {prompt}")
print(f"Response:\n{direct_agent_response}")
print(
    "Knowledge source: the model used general knowledge learned during "
    "training. The agent supplied no external knowledge or system prompt."
)
