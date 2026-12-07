# Test script for the RoutingAgent class.

import os
from pathlib import Path

from dotenv import load_dotenv

from workflow_agents.base_agents import KnowledgeAugmentedPromptAgent, RoutingAgent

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

texas_agent = KnowledgeAugmentedPromptAgent(
    openai_api_key,
    "You are a college professor",
    "You know everything about Texas",
)
europe_agent = KnowledgeAugmentedPromptAgent(
    openai_api_key,
    "You are a college professor",
    "You know everything about Europe",
)
math_agent = KnowledgeAugmentedPromptAgent(
    openai_api_key,
    "You are a college math professor",
    (
        "You know everything about math, you take prompts with numbers, "
        "extract math formulas, and show the answer without explanation"
    ),
)

routing_agent = RoutingAgent(openai_api_key, [])
routing_agent.agents = [
    {
        "name": "texas agent",
        "description": "Answer a question about Texas history, places, or culture",
        "func": lambda prompt: texas_agent.respond(prompt),
    },
    {
        "name": "europe agent",
        "description": "Answer a question about Europe, Italy, or European history",
        "func": lambda prompt: europe_agent.respond(prompt),
    },
    {
        "name": "math agent",
        "description": "Answer a prompt that contains numbers or a math problem",
        "func": lambda prompt: math_agent.respond(prompt),
    },
]

prompts = [
    "Tell me about the history of Rome, Texas",
    "Tell me about the history of Rome, Italy",
    "One story takes 2 days, and there are 20 stories",
]

for prompt in prompts:
    print(f"\nPrompt: {prompt}")
    print(f"Routed response:\n{routing_agent.route(prompt)}")
