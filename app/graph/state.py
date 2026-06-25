from typing import Any, Dict, List, Optional, TypedDict
from app.schemas import CaseType, Department, Severity


class TicketState(TypedDict, total=False):
    ticket_id: str
    channel: Optional[str]
    locale: Optional[str]
    message: str

    # Optional debug/fallback fields.
    matched_keywords: Dict[str, List[str]]
    scores: Dict[str, int]

    # Final response fields.
    case_type: CaseType
    severity: Severity
    department: Department
    agent_summary: str
    human_review_required: bool
    confidence: float

    debug: Dict[str, Any]
