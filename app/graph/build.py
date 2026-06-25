from langgraph.graph import END, START, StateGraph
from app.graph.nodes import (
    classify_case_node,
    department_node,
    safety_node,
    severity_node,
    summary_node,
)
from app.graph.state import TicketState


def build_ticket_graph():
    graph = StateGraph(TicketState)

    graph.add_node("classify_case", classify_case_node)
    graph.add_node("severity", severity_node)
    graph.add_node("department", department_node)
    graph.add_node("summary", summary_node)
    graph.add_node("safety", safety_node)

    graph.add_edge(START, "classify_case")
    graph.add_edge("classify_case", "severity")
    graph.add_edge("severity", "department")
    graph.add_edge("department", "summary")
    graph.add_edge("summary", "safety")
    graph.add_edge("safety", END)

    return graph.compile()


sort_ticket_graph = build_ticket_graph()
