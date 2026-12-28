import os
from pathlib import Path
from google.adk.agents import Agent
from google.adk.agents.remote_a2a_agent import RemoteA2aAgent

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
BASE_A2A_URL = os.getenv("A2A_BASE_URL", "http://localhost:8000/a2a")

PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")
instruction = PROMPT_PATH.read_text(encoding="utf-8")

deposit_agent = RemoteA2aAgent(
    name="deposit",
    description="Deposit account specialist for account lists, balances, recent transactions, and minimum-balance checks.",
    agent_card=f"{BASE_A2A_URL}/deposit/.well-known/agent-card.json",
)

loan_agent = RemoteA2aAgent(
    name="loan",
    description="Loan account specialist for loan details, balances, payment dates, and loan eligibility reviews.",
    agent_card=f"{BASE_A2A_URL}/loan/.well-known/agent-card.json",
)

root_agent = Agent(
    name="manager",
    model=MODEL_NAME,
    description="Front-door banking manager that answers general bank questions directly and routes deposit/loan tasks over A2A.",
    instruction=instruction,
    sub_agents=[deposit_agent, loan_agent],
)