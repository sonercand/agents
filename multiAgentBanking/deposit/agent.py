import os
from pathlib import Path
from google.adk.agents import Agent
from toolbox_core import ToolboxSyncClient

TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")
instruction = PROMPT_PATH.read_text(encoding="utf-8")

toolbox_client = ToolboxSyncClient(TOOLBOX_URL)

DEPOSIT_TOOL_NAMES = [
    "list-accounts",
    "get-account-balance",
    "get-recent-transactions",
    "check-minimum-balance",
]

try:
    tools = [toolbox_client.load_tool(name) for name in DEPOSIT_TOOL_NAMES]
except AttributeError:
    tools = toolbox_client.load_toolset("default")

root_agent = Agent(
    name="deposit",
    model=MODEL_NAME,
    description="Handles deposit account listings, specific account balances, recent transactions, and boolean minimum-balance checks.",
    instruction=instruction,
    tools=tools,
)