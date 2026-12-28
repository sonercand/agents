import logging
import os
from pathlib import Path

from google.adk.agents import Agent
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
BASE_A2A_URL = os.getenv("A2A_BASE_URL", "http://localhost:8000/a2a").rstrip("/")
PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")


def _load_prompt() -> str:
    try:
        content = PROMPT_PATH.read_text(encoding="utf-8").strip()
        if content:
            return content
    except OSError:
        logger.warning("Missing manager prompt at %s; using fallback.", PROMPT_PATH)
    return (
        "You are the banking manager agent. Answer general bank questions "
        "(hours, contact, services) directly, and delegate deposit or loan "
        "account requests to the deposit or loan sub-agents."
    )


def _card_url(agent_name: str) -> str:
    suffix = AGENT_CARD_WELL_KNOWN_PATH.lstrip("/")
    return f"{BASE_A2A_URL}/{agent_name}/{suffix}"


deposit_agent = RemoteA2aAgent(
    name="deposit",
    description=(
        "Deposit account specialist for account lists, balances, recent "
        "transactions, and minimum-balance checks."
    ),
    agent_card=_card_url("deposit"),
)

loan_agent = RemoteA2aAgent(
    name="loan",
    description=(
        "Loan account specialist for loan details, balances, payment dates, "
        "and loan eligibility reviews."
    ),
    agent_card=_card_url("loan"),
)

root_agent = Agent(
    name="manager",
    model=MODEL_NAME,
    description=(
        "Front-door banking manager that answers general bank questions "
        "directly and routes deposit/loan tasks over A2A."
    ),
    instruction=_load_prompt(),
    sub_agents=[deposit_agent, loan_agent],
)