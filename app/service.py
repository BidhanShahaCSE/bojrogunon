from app.graph.build import sort_ticket_graph
from app.schemas import TicketRequest, TicketResponse


def sort_ticket(payload: TicketRequest) -> TicketResponse:
    initial_state = {
        "ticket_id": payload.ticket_id,
        "channel": payload.channel,
        "locale": payload.locale,
        "message": payload.message,
    }

    result = sort_ticket_graph.invoke(initial_state)

    return TicketResponse(
        ticket_id=payload.ticket_id,
        case_type=result.get("case_type", "other"),
        severity=result.get("severity", "low"),
        department=result.get("department", "customer_support"),
        agent_summary=result.get("agent_summary", "Customer reports an issue requiring support review."),
        human_review_required=bool(result.get("human_review_required", False)),
        confidence=float(result.get("confidence", 0.5)),
    )
