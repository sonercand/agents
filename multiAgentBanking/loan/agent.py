import logging
import os
from pathlib import Path

from google.adk.agents import Agent
from google.adk.tools.agent_tool import AgentTool
from toolbox_core import ToolboxSyncClient

from .loan import loan_approval_agent, loan_info_tool

logger = logging.getLogger(__name__)

TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")


def _load_prompt() -> str:
    try:
        content = PROMPT_PATH.read_text(encoding="utf-8").strip()
        if content:
            return content
    except OSError:
        logger.warning("Missing loan agent prompt at %s; using fallback.", PROMPT_PATH)
    return (
        "You are the loan specialist agent. Use read-only loan tools for balances, "
        "loan lists, and payment dates, and delegate new loan eligibility or "
        "approval requests to loan_approval_agent."
    )


def _build_tools() -> list:
    client = ToolboxSyncClient(TOOLBOX_URL)
    loaded_tools = [
        loan_info_tool,
        client.load_tool("list-loans"),
        client.load_tool("get-loan-balance"),
        client.load_tool("get-next-payment-date"),
    ]
    # Deduplicate in case get-total-loan-balance is also returned by Toolbox.
    deduped = []
    seen = set()
    for tool in loaded_tools:
        tool_name = getattr(tool, "name", None) or id(tool)
        if tool_name not in seen:
            seen.add(tool_name)
            deduped.append(tool)
    deduped.append(AgentTool(agent=loan_approval_agent))
    return deduped


instruction = _load_prompt()
tools = _build_tools()

root_agent = Agent(
    name="loan",
    model=MODEL_NAME,
    description=(
        "Loan account specialist for listing loans, checking balances, "
        "viewing payment dates, and evaluating loan eligibility."
    ),
    instruction=instruction,
    tools=tools,
)