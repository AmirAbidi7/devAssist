"""Approval flow through the real graph: interrupt pauses, resume writes once."""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents.approval import make_approval_node
from app.agents.clarify import make_clarify_node
from app.agents.draft import make_draft_node
from app.agents.supervisor import RouteDecision, make_supervisor_node
from app.agents.support import make_support_node
from app.graph import build_graph
from app.models import DocsAnswer


class FakeInsert:
    def __init__(self):
        self.calls = []

    async def __call__(self, *, thread_id, ticket):
        self.calls.append((thread_id, ticket))
        return {"id": 42, **ticket, "status": "open", "thread_id": thread_id}


def build_test_graph(insert):
    async def structured(schema, messages):
        if schema.__name__ == "RouteDecision":
            return RouteDecision(route="support", reason="broken")
        if schema.__name__ == "TicketDraft":
            return schema(title="Login loop", description="login loops", priority="medium")
        raise AssertionError(schema)

    async def docs_structured(schema, messages):
        return DocsAnswer(answer="n/a", cited=[])

    async def no_duplicate(_msg):
        return None

    return build_graph(
        supervisor_node=make_supervisor_node(structured_call=structured),
        docs_node=lambda state: {"route": "docs"},  # not exercised here
        clarify_node=make_clarify_node(),
        support_node=make_support_node(search=no_duplicate),
        draft_node=make_draft_node(structured_call=structured),
        approval_node=make_approval_node(insert=insert),
        checkpointer=InMemorySaver(),
    )


CONFIG = {"configurable": {"thread_id": "t-1"}, "recursion_limit": 8}


async def test_interrupt_pauses_and_approve_writes_once():
    insert = FakeInsert()
    graph = build_test_graph(insert)

    result = await graph.ainvoke({"message": "login loops forever", "thread_id": "t-1"}, CONFIG)
    assert "__interrupt__" in result
    assert result["status"] == "pending_approval"
    assert insert.calls == []  # nothing written before approval

    resumed = await graph.ainvoke(
        Command(
            resume={
                "decision": "approve",
                "ticket": {"title": "Edited", "description": "login loops", "priority": "high"},
            }
        ),
        CONFIG,
    )
    assert resumed["status"] == "approved"
    assert resumed["ticket"]["title"] == "Edited"
    assert len(insert.calls) == 1

    # Resuming a finished thread is a no-op and must not write again.
    again = await graph.ainvoke(Command(resume={"decision": "approve", "ticket": {}}), CONFIG)
    assert len(insert.calls) == 1
    assert again["ticket"]["id"] == 42


async def test_reject_writes_nothing():
    insert = FakeInsert()
    graph = build_test_graph(insert)
    config = {"configurable": {"thread_id": "t-2"}, "recursion_limit": 8}

    await graph.ainvoke({"message": "login loops", "thread_id": "t-2"}, config)
    resumed = await graph.ainvoke(Command(resume={"decision": "reject", "ticket": {}}), config)
    assert resumed["status"] == "rejected"
    assert insert.calls == []
