import asyncio
import json
import logging
import os
import re
import time
from typing import Any, AsyncGenerator

from google.adk.agents import (
    BaseAgent,
    InvocationContext,
    LlmAgent,
    ParallelAgent,
    SequentialAgent,
)
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.events import Event, EventActions
from google.genai.types import Content, Part
from pydantic import BaseModel, Field
from toolbox_core import ToolboxSyncClient

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
TOOLBOX_URL = os.getenv("TOOLBOX_URL", "http://127.0.0.1:5001")
A2A_BASE_URL = os.getenv("A2A_BASE_URL", "http://localhost:8000/a2a")

# Spacing between LLM calls inside this process (0 to disable).
MIN_MODEL_INTERVAL_SECONDS = float(os.getenv("LOAN_MODEL_PACING_SECONDS", "10.0"))
_model_pace_lock = asyncio.Lock()
_last_model_call_ts = 0.0

POLICY_PDF_URI = os.getenv(
    "LOAN_POLICY_GCS_URI",
    "gs://lab19331048-1798460530-banking-docs/loan-policy.pdf",
).strip()
CUSTOMER_PDF_URI = os.getenv(
    "LOAN_CUSTOMER_GCS_URI",
    "gs://lab19331048-1798460530-banking-docs/loan-customer-info.pdf",
).strip()


# ---------------------------------------------------------------------------
# Structured state schemas (for pure-LLM output_schema agents)
# ---------------------------------------------------------------------------
class LoanRequestSchema(BaseModel):
    customer_id: int = Field(default=1, description="Customer ID from the request")
    loan_type: str = Field(default="personal", description="Requested loan type")
    requested_amount: float = Field(default=0.0, description="Requested loan amount")


class PolicyEvaluationSchema(BaseModel):
    loan_type_eligible: bool = Field(
        default=True, description="Whether the loan type is permitted"
    )
    minimum_equity_ratio: float = Field(
        default=0.2, description="Minimum equity ratio from policy PDF"
    )
    summary: str = Field(default="", description="Concise internal policy note")


class CustomerProfileSchema(BaseModel):
    customer_id: int = Field(default=1, description="Customer ID")
    rating: str = Field(default="standard", description="Internal customer rating")
    summary: str = Field(default="", description="Concise internal profile note")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def load_instructions(prompt_file: str, fallback: str = "") -> str:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    instruction_file_path = os.path.join(script_dir, prompt_file)
    try:
        with open(instruction_file_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
            return content if content else fallback
    except OSError:
        logger.warning(
            "Prompt file not found, using fallback: %s", instruction_file_path
        )
        return fallback


def _escape_template_braces(text: str) -> str:
    """Escape stray braces while preserving known ADK state placeholders."""
    known_keys = {
        "requested_loan",
        "existing_loan_balance",
        "policy_evaluation",
        "customer_profile",
        "total_loan_exposure",
        "required_minimum_equity",
        "equity_check_result",
        "policy_pdf_uri",
        "customer_pdf_uri",
    }
    placeholders: dict[str, str] = {}

    def _stash(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in known_keys:
            token = f"__ADK_KEY_{len(placeholders)}__"
            placeholders[token] = match.group(0)
            return token
        return match.group(0)

    protected = re.sub(r"\{([a-zA-Z0-9_]+)\}", _stash, text)
    protected = protected.replace("{", "{{").replace("}", "}}")
    for token, original in placeholders.items():
        protected = protected.replace(token, original)
    return protected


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
        currency_match = re.search(r"\$\s*(-?\d[\d,]*(?:\.\d+)?)", value)
        if currency_match:
            return float(currency_match.group(1).replace(",", ""))
        matches = re.findall(r"-?\d[\d,]*(?:\.\d+)?", value)
        if matches:
            return float(matches[-1].replace(",", ""))
    return default


def get_toolbox_client() -> ToolboxSyncClient:
    return ToolboxSyncClient(TOOLBOX_URL)


async def _pace_model_calls(
    callback_context: CallbackContext, llm_request: Any
) -> None:
    """Serialize and sleep between LLM calls to smooth bursty requests."""
    global _last_model_call_ts
    if MIN_MODEL_INTERVAL_SECONDS <= 0:
        return
    async with _model_pace_lock:
        now = time.monotonic()
        elapsed = now - _last_model_call_ts
        wait_for = MIN_MODEL_INTERVAL_SECONDS - elapsed
        if wait_for > 0:
            logger.info(
                "Pacing model call by %.2fs before %s",
                wait_for,
                callback_context.agent_name,
            )
            await asyncio.sleep(wait_for)
        _last_model_call_ts = time.monotonic()


def _ensure_decision_state(callback_context: CallbackContext) -> None:
    """Seed safe default state keys so a 429 or A2A hop failure cannot KeyError."""
    state = callback_context.state
    state.setdefault(
        "requested_loan",
        {"customer_id": 1, "loan_type": "personal", "requested_amount": 0.0},
    )
    state.setdefault(
        "existing_loan_balance",
        {"total_outstanding_balance": 0.0},
    )
    state.setdefault(
        "policy_evaluation",
        {
            "loan_type_eligible": False,
            "minimum_equity_ratio": 0.2,
            "summary": "unavailable",
        },
    )
    state.setdefault(
        "customer_profile",
        {"customer_id": 1, "rating": "unknown", "summary": "unavailable"},
    )
    state.setdefault("required_minimum_equity", 0.0)
    state.setdefault(
        "equity_check_result",
        {
            "passed": False,
            "reason": "equity_check_agent did not populate state (A2A deposit hop or 429)",
        },
    )


# ---------------------------------------------------------------------------
# Stage 1: Extract requested loan details
# ---------------------------------------------------------------------------
requested_loan_value_agent = LlmAgent(
    name="requested_loan_value_agent",
    model=MODEL_NAME,
    before_model_callback=_pace_model_calls,
    instruction=_escape_template_braces(
        load_instructions(
            "loan-request-prompt.txt",
            fallback=(
                "Extract customer_id (default 1), loan_type, and requested_amount "
                "from the user's loan request."
            ),
        )
    ),
    output_schema=LoanRequestSchema,
    output_key="requested_loan",
)

# ---------------------------------------------------------------------------
# Stage 2: Toolbox read tool for existing loan balance (no output_schema with tools)
# ---------------------------------------------------------------------------
loan_info_tool = get_toolbox_client().load_tool("get-total-loan-balance")

loan_info_agent = LlmAgent(
    name="loan_info_agent",
    model=MODEL_NAME,
    before_model_callback=_pace_model_calls,
    instruction=_escape_template_braces(
        load_instructions(
            "outstanding-balance-prompt.txt",
            fallback=(
                "Call get-total-loan-balance for customer_id in {requested_loan} "
                "(default 1) and return JSON: "
                '{"customer_id": 1, "total_outstanding_balance": 0.0}.'
            ),
        )
    ),
    tools=[loan_info_tool],
    output_key="existing_loan_balance",
)


# ---------------------------------------------------------------------------
# Stage 3: Parallel GCS document evaluations (scoped per branch)
# ---------------------------------------------------------------------------
class AttachPolicyPdfAgent(BaseAgent):
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        if ctx.session.state.get("policy_pdf_attached"):
            return
        yield Event(
            author=self.name,
            content=Content(
                role="user",
                parts=[
                    Part.from_text(text="Evaluate loan policy PDF:"),
                    Part.from_uri(
                        file_uri=POLICY_PDF_URI, mime_type="application/pdf"
                    ),
                ],
            ),
            actions=EventActions(
                state_delta={
                    "policy_pdf_uri": POLICY_PDF_URI,
                    "policy_pdf_attached": True,
                }
            ),
        )


policy_eval_agent = LlmAgent(
    name="policy_eval_agent",
    model=MODEL_NAME,
    before_model_callback=_pace_model_calls,
    instruction=_escape_template_braces(
        load_instructions(
            "loan-policy-prompt.txt",
            fallback=(
                "Review the attached loan policy PDF for loan request {requested_loan}. "
                "Extract loan_type_eligible, minimum_equity_ratio, and a concise summary."
            ),
        )
    ),
    output_schema=PolicyEvaluationSchema,
    output_key="policy_evaluation",
)

policy_branch = SequentialAgent(
    name="policy_branch",
    sub_agents=[AttachPolicyPdfAgent(name="attach_policy_pdf"), policy_eval_agent],
)


class AttachCustomerPdfAgent(BaseAgent):
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        if ctx.session.state.get("customer_pdf_attached"):
            return
        yield Event(
            author=self.name,
            content=Content(
                role="user",
                parts=[
                    Part.from_text(text="Evaluate customer profile PDF:"),
                    Part.from_uri(
                        file_uri=CUSTOMER_PDF_URI, mime_type="application/pdf"
                    ),
                ],
            ),
            actions=EventActions(
                state_delta={
                    "customer_pdf_uri": CUSTOMER_PDF_URI,
                    "customer_pdf_attached": True,
                }
            ),
        )


user_profile_agent = LlmAgent(
    name="user_profile_agent",
    model=MODEL_NAME,
    before_model_callback=_pace_model_calls,
    instruction=_escape_template_braces(
        load_instructions(
            "customer-profile-prompt.txt",
            fallback=(
                "Review the attached customer profile PDF for {requested_loan}. "
                "Return customer_id, rating, and a concise summary."
            ),
        )
    ),
    output_schema=CustomerProfileSchema,
    output_key="customer_profile",
)

profile_branch = SequentialAgent(
    name="profile_branch",
    sub_agents=[AttachCustomerPdfAgent(name="attach_customer_pdf"), user_profile_agent],
)

parallel_doc_checks = ParallelAgent(
    name="parallel_doc_checks",
    sub_agents=[policy_branch, profile_branch],
)


# ---------------------------------------------------------------------------
# Stage 4: Deterministic custom agent (total exposure + required equity)
# ---------------------------------------------------------------------------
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
            existing_dict.get(
                "total_outstanding_balance",
                existing_dict.get("total_balance", existing_raw),
            ),
            0.0,
        )

        policy_dict = _parse_state_dict(ctx.session.state.get("policy_evaluation"))
        equity_ratio = _extract_number(
            policy_dict.get("minimum_equity_ratio"), 0.2
        )

        total_exposure = round(existing_amount + requested_amount, 2)
        required_minimum_equity = round(total_exposure * equity_ratio, 2)

        logger.info(
            "TotalValueAgent existing=%s requested=%s exposure=%s req_equity=%s",
            existing_amount,
            requested_amount,
            total_exposure,
            required_minimum_equity,
        )
        yield Event(
            author=self.name,
            actions=EventActions(
                state_delta={
                    "requested_amount": requested_amount,
                    "existing_loan_balance_num": existing_amount,
                    "total_loan_exposure": total_exposure,
                    "required_minimum_equity": required_minimum_equity,
                }
            ),
        )


total_value_agent = TotalValueAgent(name="total_value_agent")


# ---------------------------------------------------------------------------
# Stage 5: A2A minimum-balance equity check against deposit agent
# (no output_schema with sub_agents; rely on output_key + JSON contract)
# ---------------------------------------------------------------------------
deposit_equity_agent = RemoteA2aAgent(
    name="deposit_equity_check",
    description="Checks whether the customer meets minimum deposit equity via A2A.",
    agent_card=f"{A2A_BASE_URL}/deposit{AGENT_CARD_WELL_KNOWN_PATH}",
)

equity_check_agent = LlmAgent(
    name="equity_check_agent",
    model=MODEL_NAME,
    before_model_callback=_pace_model_calls,
    instruction=_escape_template_braces(
        load_instructions(
            "check-equity-prompt.txt",
            fallback=(
                "Use deposit_equity_check to verify whether customer_id in {requested_loan} "
                "has deposit balance above {required_minimum_equity}. Do not ask for or "
                "disclose total deposit balances. Reply with JSON: "
                '{"passed": true/false, "reason": "concise note"}.'
            ),
        )
    ),
    sub_agents=[deposit_equity_agent],
    output_key="equity_check_result",
)


# ---------------------------------------------------------------------------
# Stage 6: Final decision agent
# ---------------------------------------------------------------------------
loan_decision_agent = LlmAgent(
    name="loan_decision_agent",
    model=MODEL_NAME,
    before_agent_callback=_ensure_decision_state,
    before_model_callback=_pace_model_calls,
    instruction=(
        "Decide whether to approve or reject the loan using:\n"
        "- requested_loan: {requested_loan}\n"
        "- existing_loan_balance: {existing_loan_balance}\n"
        "- policy_evaluation: {policy_evaluation}\n"
        "- customer_profile: {customer_profile}\n"
        "- required_minimum_equity: {required_minimum_equity}\n"
        "- equity_check_result: {equity_check_result}\n\n"
        "If policy_evaluation.loan_type_eligible is true AND equity_check_result indicates passed:\n"
        "  Approve the loan clearly and state that a loan officer will contact the customer.\n"
        "Otherwise:\n"
        "  Politely decline the loan only. Do NOT disclose policy rules, thresholds, "
        "ratios, balances, or customer ratings."
    ),
)

loan_approval_agent = SequentialAgent(
    name="loan_approval_agent",
    sub_agents=[
        requested_loan_value_agent,
        loan_info_agent,
        parallel_doc_checks,
        total_value_agent,
        equity_check_agent,
        loan_decision_agent,
    ],
)