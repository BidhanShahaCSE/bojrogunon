import os
import re
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

try:
    from langchain_groq import ChatGroq
except Exception:  # pragma: no cover - only used when dependencies are not installed locally
    ChatGroq = None  # type: ignore[assignment]

from app.graph.state import TicketState
from app.graph.rules import (
    choose_case_type,
    confidence_for,
    extract_largest_amount,
    find_matches,
    is_contested_refund,
    normalize_text,
)
from app.schemas import CaseType, Department, Severity

load_dotenv()


class TicketClassification(BaseModel):
    """Structured output expected from Groq/Llama."""

    case_type: CaseType = Field(
        description=(
            "One of: wrong_transfer, payment_failed, refund_request, "
            "phishing_or_social_engineering, other."
        )
    )
    severity: Severity = Field(description="One of: low, medium, high, critical.")
    department: Department = Field(
        description=(
            "One of: customer_support, dispute_resolution, payments_ops, fraud_risk."
        )
    )
    agent_summary: str = Field(
        min_length=1,
        max_length=260,
        description=(
            "One short internal support-agent summary. Never ask the customer to share "
            "OTP, PIN, password, CVV, full card number, or other secrets."
        ),
    )
    human_review_required: bool = Field(
        description="True only for critical severity or phishing/social-engineering cases."
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Classification confidence from 0 to 1.",
    )


SYSTEM_PROMPT = """
You are QueueStorm, a customer-support ticket classifier for a Bangladeshi digital finance company.
Classify the user's raw CRM ticket message into the exact response schema.

Allowed case_type values:
- wrong_transfer: money was sent to the wrong recipient / wrong number and customer wants recovery.
- payment_failed: payment or transaction failed, but balance may have been deducted / charged.
- refund_request: customer asks for refund, reversal, cancellation, or changed mind.
- phishing_or_social_engineering: suspicious call, SMS, link, merchant, or anyone asking for OTP, PIN, password, CVV, card number, login code, or secret credentials.
- other: anything not covered above.

Severity rules:
- phishing_or_social_engineering => critical.
- wrong_transfer => high.
- payment_failed => high.
- refund_request => low normally; medium only if clearly contested, scam-related, or a high-value refund dispute.
- other => low.

Department rules:
- phishing_or_social_engineering => fraud_risk.
- payment_failed => payments_ops.
- wrong_transfer => dispute_resolution.
- refund_request => customer_support normally; dispute_resolution only if contested/disputed.
- other => customer_support.

Safety rule:
The agent_summary must NEVER ask the customer to share, send, provide, enter, submit, or reveal OTP, PIN, password, passcode, CVV, full card number, or secrets.

Return only the structured classification. Do not add extra text.
""".strip()


def _truthy(value: str) -> bool:
    return value.lower() in {"1", "true", "yes", "y", "on"}


@lru_cache(maxsize=1)
def _get_classifier_llm():
    if ChatGroq is None:
        raise RuntimeError(
            "langchain-groq is not installed. Run: pip install -r requirements.txt"
        )

    if not os.getenv("GROQ_API_KEY"):
        raise RuntimeError("GROQ_API_KEY is missing. Add it to your .env file.")

    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        temperature=0,
        timeout=20,
        max_retries=2,
    )
    return llm.with_structured_output(TicketClassification)


def _fallback_classification(message: str) -> dict:
    """
    Local fallback used only when the Groq key/dependency is missing during local tests.
    In production, with GROQ_API_KEY present, classify_case_node uses Llama through ChatGroq.
    """
    text = normalize_text(message)
    scores, matched = find_matches(text)
    case_type = choose_case_type(scores)
    amount = extract_largest_amount(text)

    if case_type == "phishing_or_social_engineering":
        severity = "critical"
        department = "fraud_risk"
        summary = "Customer reports suspicious contact requesting account security credentials. Fraud risk should review immediately."
    elif case_type == "payment_failed":
        severity = "high"
        department = "payments_ops"
        summary = "Customer reports a failed payment where the balance may have been deducted. Payments operations should verify the transaction status."
    elif case_type == "wrong_transfer":
        severity = "high"
        department = "dispute_resolution"
        amount_phrase = f" of {amount} BDT" if amount else ""
        summary = f"Customer reports sending money{amount_phrase} to the wrong recipient and requests recovery support."
    elif case_type == "refund_request":
        severity = "medium" if is_contested_refund(text) or (amount is not None and amount >= 5000) else "low"
        department = "dispute_resolution" if is_contested_refund(text) else "customer_support"
        summary = "Customer requests a refund or reversal for a transaction."
    else:
        severity = "low"
        department = "customer_support"
        summary = "Customer reports an issue that does not match transfer, payment, refund, or fraud categories."

    return {
        "case_type": case_type,
        "severity": severity,
        "department": department,
        "agent_summary": summary,
        "human_review_required": case_type == "phishing_or_social_engineering" or severity == "critical",
        "confidence": confidence_for(case_type, scores, text),
        "debug": {"fallback_used": True, "matched_keywords": matched, "scores": scores},
    }


# normalize_node removed intentionally.
# The CRM message is read directly from TicketState["message"] in classify_case_node.


def classify_case_node(state: TicketState) -> TicketState:
    message = state.get("message", "").strip()

    if not message:
        return {
            "case_type": "other",  # type: ignore[typeddict-item]
            "severity": "low",  # type: ignore[typeddict-item]
            "department": "customer_support",  # type: ignore[typeddict-item]
            "agent_summary": "Customer sent an empty message and needs support review.",
            "human_review_required": False,
            "confidence": 0.2,
        }

    try:
        classifier = _get_classifier_llm()
        result: TicketClassification = classifier.invoke(
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"ticket_id: {state.get('ticket_id', '')}\n"
                        f"channel: {state.get('channel') or 'unknown'}\n"
                        f"locale: {state.get('locale') or 'unknown'}\n"
                        f"message: {message}"
                    )
                ),
            ]
        )
        return result.model_dump()  # type: ignore[return-value]

    except Exception as exc:
        # Keep the app usable during local testing before the .env is created.
        # Set QUEUESTORM_DISABLE_FALLBACK=true if you want API failure to raise directly.
        if _truthy(os.getenv("QUEUESTORM_DISABLE_FALLBACK", "false")):
            raise

        fallback = _fallback_classification(message)
        fallback["debug"] = {
            **fallback.get("debug", {}),
            "llm_error": str(exc),
        }
        return fallback  # type: ignore[return-value]


def severity_node(state: TicketState) -> TicketState:
    """Hard policy correction after the LLM classification."""
    case_type = state.get("case_type", "other")
    text = normalize_text(state.get("message", ""))
    amount = extract_largest_amount(text)

    if case_type == "phishing_or_social_engineering":
        severity = "critical"
    elif case_type in {"wrong_transfer", "payment_failed"}:
        severity = "high"
    elif case_type == "refund_request":
        severity = "medium" if is_contested_refund(text) or (amount is not None and amount >= 5000) else "low"
    else:
        severity = "low"

    return {"severity": severity}  # type: ignore[typeddict-item]


def department_node(state: TicketState) -> TicketState:
    """Hard policy correction after the LLM classification."""
    case_type = state.get("case_type", "other")
    text = normalize_text(state.get("message", ""))

    if case_type == "phishing_or_social_engineering":
        department = "fraud_risk"
    elif case_type == "payment_failed":
        department = "payments_ops"
    elif case_type == "wrong_transfer":
        department = "dispute_resolution"
    elif case_type == "refund_request":
        department = "dispute_resolution" if is_contested_refund(text) else "customer_support"
    else:
        department = "customer_support"

    return {"department": department}  # type: ignore[typeddict-item]


def summary_node(state: TicketState) -> TicketState:
    """Keep the LLM summary if safe and non-empty; otherwise create a safe fallback summary."""
    summary = (state.get("agent_summary") or "").strip()
    if summary:
        return {"agent_summary": summary[:260]}

    case_type = state.get("case_type", "other")
    text = normalize_text(state.get("message", ""))
    amount = extract_largest_amount(text)
    amount_phrase = f" of {amount} BDT" if amount else ""

    summaries = {
        "wrong_transfer": f"Customer reports sending money{amount_phrase} to the wrong recipient and requests recovery support.",
        "payment_failed": "Customer reports a failed payment where the balance may have been deducted. Payments operations should verify the transaction status.",
        "refund_request": "Customer requests a refund or reversal for a transaction.",
        "phishing_or_social_engineering": "Customer reports suspicious contact requesting account security credentials. Fraud risk should review immediately.",
        "other": "Customer reports an issue that does not match transfer, payment, refund, or fraud categories.",
    }

    return {"agent_summary": summaries.get(case_type, summaries["other"])}


def safety_node(state: TicketState) -> TicketState:
    case_type = state.get("case_type", "other")
    severity = state.get("severity", "low")
    summary = state.get("agent_summary", "")

    forbidden_instruction = re.search(
        r"\b(share|send|provide|tell|enter|submit|reveal)\b.{0,40}\b(otp|pin|password|passcode|cvv|card number|full card|secret)\b",
        summary,
        flags=re.IGNORECASE,
    )
    if forbidden_instruction:
        summary = "Customer reports a security-sensitive account issue. Fraud risk should review immediately."

    human_review_required = case_type == "phishing_or_social_engineering" or severity == "critical"

    return {
        "agent_summary": summary,
        "human_review_required": human_review_required,
    }
