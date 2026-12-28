import os
from pathlib import Path

from google.adk.agents import Agent
from google.adk.tools.agent_tool import AgentTool
from toolbox_core import ToolboxSyncClient

from .loan import loan_approval_agent

TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

PROMPT_PATH = Path(__file__).with_name("agent-prompt.txt")
instruction = PROMPT_PATH.read_text(encoding="utf-8")

toolbox_client = ToolboxSyncClient(TOOLBOX_URL)
tools = [
    toolbox_client.load_tool("list-loans"),
    toolbox_client.load_tool("get-loan-balance"),
    toolbox_client.load_tool("get-total-loan-balance"),
    toolbox_client.load_tool("get-next-payment-date"),
    AgentTool(agent=loan_approval_agent),
]

root_agent = Agent(
    name="loan",
    model=MODEL_NAME,
    description="Loan account specialist for listing loans, checking balances, viewing payment dates, and evaluating loan eligibility.",
    instruction=instruction,
    tools=tools,
)