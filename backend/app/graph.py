"""Graph wiring.

Milestone 1: START -> docs -> END.
Milestone 2 adds the supervisor and support/clarify branches; milestone 3
adds the approval interrupt. State fields for later milestones are declared
now so the schema does not churn.
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph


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
    # M2/M3
    draft: dict | None
    duplicate: dict | None
    ticket: dict | None
    decision: str | None
    edits: dict | None
    error: str | None


def build_graph(*, docs_node, checkpointer=None):
    builder = StateGraph(State)
    builder.add_node("docs", docs_node)
    builder.add_edge(START, "docs")
    builder.add_edge("docs", END)
    return builder.compile(checkpointer=checkpointer)
