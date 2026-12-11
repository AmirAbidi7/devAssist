"""Graph wiring.

Milestone 2::

    START -> supervisor -+- docs ------> END
                         +- clarify ---> END
                         +- support -+- duplicate -> END
                                     +- draft -----> END

Milestone 3 inserts the approval node (interrupt) after draft.
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents.supervisor import route_decision
from app.agents.support import support_route


class State(TypedDict, total=False):
    message: str
    thread_id: str
    route: str
    reason: str
    answer: str | None
    sources: list[str]
    refused: bool
    refusal_reason: str | None
    chunks: list[dict]
    status: str
    # support flow
    draft: dict | None
    duplicate: dict | None
    ticket: dict | None
    # M3 approval
    decision: str | None
    edits: dict | None
    error: str | None


def build_graph(
    *,
    supervisor_node,
    docs_node,
    clarify_node,
    support_node,
    draft_node,
    approval_node,
    checkpointer=None,
):
    builder = StateGraph(State)
    builder.add_node("supervisor", supervisor_node)
    builder.add_node("docs", docs_node)
    builder.add_node("clarify", clarify_node)
    builder.add_node("support", support_node)
    builder.add_node("draft", draft_node)
    builder.add_node("approval", approval_node)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor",
        route_decision,
        {"docs": "docs", "support": "support", "clarify": "clarify"},
    )
    builder.add_edge("docs", END)
    builder.add_edge("clarify", END)
    builder.add_conditional_edges(
        "support",
        support_route,
        {"duplicate_end": END, "draft": "draft"},
    )
    builder.add_edge("draft", "approval")
    builder.add_edge("approval", END)
    return builder.compile(checkpointer=checkpointer)
