import os
from pathlib import Path
from google.adk.agents import Agent
from toolbox_core import ToolboxSyncClient

TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")
instruction = PROMPT_PATH.read_text(encoding="utf-8")

LOAN_TOOL_NAMES = [
    "list-loans",
    "get-loan-balance",
    "get-total-loan-balance",
    "get-next-payment-date",
]

toolbox_client = ToolboxSyncClient(TOOLBOX_URL)

try:
    tools = [toolbox_client.load_tool(name) for name in LOAN_TOOL_NAMES]
except AttributeError:
    tools = toolbox_client.load_toolset("loan")

root_agent = Agent(
    name="loan",
    model=MODEL_NAME,
    description="Loan account specialist for listing loans, checking individual and total loan balances, and viewing next payment dates.",
    instruction=instruction,
    tools=tools,
)