import json
import logging
import os
import re
from typing import Any, AsyncGenerator

from google.adk.agents import BaseAgent, InvocationContext, LlmAgent, SequentialAgent
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.events import Event, EventActions
from google.genai.types import Content, Part
from toolbox_core import ToolboxSyncClient

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
A2A_BASE_URL = os.getenv("A2A_BASE_URL", "http://localhost:8000/a2a")

POLICY_PDF_URI = os.getenv(
    "LOAN_POLICY_GCS_URI",
    "gs://lab19331048-1798460530-banking-docs/loan-policy.pdf",
).strip()
CUSTOMER_PDF_URI = os.getenv(
    "LOAN_CUSTOMER_GCS_URI",
    "gs://lab19331048-1798460530-banking-docs/loan-customer-info.pdf",
).strip()


def load_instructions(prompt_file: str) -> str:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    instruction_file_path = os.path.join(script_dir, prompt_file)
    with open(instruction_file_path, "r", encoding="utf-8") as f:
        return f.read()


def _parse_state_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S)
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def _extract_number(value: Any, default: float = 0.0) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        match = re.search(r"-?\d[\d,]*(?:\.\d+)?", value)
        if match:
            return float(match.group(0).replace(",", ""))
    return default


# Stage 2: Toolbox read tool for existing loan balances
_toolbox_client = ToolboxSyncClient(TOOLBOX_URL)
loan_info_tool = _toolbox_client.load_tool("get-total-loan-balance")

loan_info_agent = LlmAgent(
    name="loan_info_agent",
    model=MODEL_NAME,
    instruction=(
        "Call get-total-loan-balance for the customer referenced in the loan request "
        "(default customer_id=1) and return their current total loan balance."
    ),
    tools=[loan_info_tool],
    output_key="existing_loan_balance",
)


class AttachLoanDocsAgent(BaseAgent):
    """Attaches policy and customer profile PDFs from GCS into session state."""

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        state_delta = {
            "policy_pdf_uri": POLICY_PDF_URI,
            "customer_pdf_uri": CUSTOMER_PDF_URI,
        }
        parts = [
            Part.from_text(text="Reference loan documents:"),
            Part.from_uri(file_uri=POLICY_PDF_URI, mime_type="application/pdf"),
            Part.from_uri(file_uri=CUSTOMER_PDF_URI, mime_type="application/pdf"),
        ]
        yield Event(
            author=self.name,
            content=Content(role="user", parts=parts),
            actions=EventActions(state_delta=state_delta),
        )


# Stage 4a: Extract requested loan amount & customer ID
requested_loan_value_agent = LlmAgent(
    name="requested_loan_value_agent",
    model=MODEL_NAME,
    instruction=(
        "Extract the loan application details from the conversation as JSON with keys: "
        '{"customer_id": 1, "loan_type": "personal", "requested_amount": 0.0}. '
        "Default customer_id to 1 if omitted."
    ),
    output_key="requested_loan",
)


# Stage 4b: Deterministic total exposure calculation (existing + requested)
class TotalValueAgent(BaseAgent):
    def __init__(self, name: str):
        super().__init__(name=name)

    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        req = _parse_state_dict(ctx.session.state.get("requested_loan"))
        requested_amount = _extract_number(req.get("requested_amount"), 0.0)

        existing_raw = ctx.session.state.get("existing_loan_balance")
        existing_dict = _parse_state_dict(existing_raw)
        existing_amount = _extract_number(
            existing_dict.get("total_balance", existing_raw), 0.0
        )

        total_exposure = round(existing_amount + requested_amount, 2)
        logger.info(
            "TotalValueAgent existing=%s requested=%s total=%s",
            existing_amount,
            requested_amount,
            total_exposure,
        )
        yield Event(
            author=self.name,
            actions=EventActions(
                state_delta={
                    "requested_amount": requested_amount,
                    "existing_loan_balance_num": existing_amount,
                    "total_loan_exposure": total_exposure,
                }
            ),
        )


total_value_agent = TotalValueAgent(name="total_value_agent")

# Stage 4c: Check user's deposit equity over A2A (uses deposit agent's minimum-balance check)
deposit_equity_agent = RemoteA2aAgent(
    name="deposit_equity_check",
    description="Checks whether the customer meets minimum deposit equity requirements over A2A.",
    agent_card=f"{A2A_BASE_URL}/deposit{AGENT_CARD_WELL_KNOWN_PATH}",
)

equity_check_agent = LlmAgent(
    name="equity_check_agent",
    model=MODEL_NAME,
    instruction=(
        "Using the deposit_equity_check sub-agent, verify whether customer "
        "{requested_loan} meets the minimum deposit balance for total exposure "
        "{total_loan_exposure} according to the policy PDF ({policy_pdf_uri}). "
        "Do not ask for or disclose aggregate deposit totals; return a concise "
        "boolean-style eligibility note (PASS or FAIL)."
    ),
    sub_agents=[deposit_equity_agent],
    output_key="equity_check_result",
)

# Stage 4d: Final approval/rejection decision agent
loan_decision_agent = LlmAgent(
    name="loan_decision_agent",
    model=MODEL_NAME,
    instruction=(
        "Evaluate loan eligibility using:\n"
        "- requested_loan: {requested_loan}\n"
        "- existing_loan_balance: {existing_loan_balance}\n"
        "- total_loan_exposure: {total_loan_exposure}\n"
        "- equity_check_result: {equity_check_result}\n"
        "- policy_pdf_uri: {policy_pdf_uri}\n"
        "- customer_pdf_uri: {customer_pdf_uri}\n\n"
        "If eligible and approved: clearly approve the loan and state that a "
        "loan officer will contact the customer.\n"
        "If NOT eligible: politely decline only. Do NOT disclose policy rules, "
        "numeric thresholds, equity ratios, balances, or credit ratings."
    ),
)

loan_approval_agent = SequentialAgent(
    name="loan_approval_agent",
    sub_agents=[
        AttachLoanDocsAgent(name="attach_loan_docs"),
        loan_info_agent,
        requested_loan_value_agent,
        total_value_agent,
        equity_check_agent,
        loan_decision_agent,
    ],
)