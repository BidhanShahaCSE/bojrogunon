from fastapi import FastAPI
from app.schemas import TicketRequest, TicketResponse
from app.service import sort_ticket

app = FastAPI(
    title="QueueStorm Ticket Sorter",
    description="FastAPI + LangGraph service that classifies CRM tickets for the SUST CSE Carnival 2026 warmup task.",
    version="1.0.0",
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "queuesortm-ticket-sorter"}


@app.post("/sort-ticket", response_model=TicketResponse)
def sort_ticket_endpoint(payload: TicketRequest) -> TicketResponse:
    return sort_ticket(payload)
