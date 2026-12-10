from app.agents.clarify import CLARIFY_TEXT, make_clarify_node
from app.agents.draft import TicketDraft, make_draft_node
from app.agents.supervisor import RouteDecision, make_supervisor_node, route_decision
from app.agents.support import make_support_node, support_route


async def _structured_returning(value):
    async def call(schema, messages):
        return value

    return call


async def test_supervisor_routes_each_way():
    for route in ("docs", "support", "clarify"):
        node = make_supervisor_node(
            structured_call=await _structured_returning(
                RouteDecision(route=route, reason="because")
            )
        )
        out = await node({"message": "x" * 5000})
        assert out == {"route": route, "reason": "because"}
        assert route_decision(out) == route


async def test_clarify_is_static():
    node = make_clarify_node()
    out = await node({"message": "hi there", "route": "clarify"})
    assert out["answer"] == CLARIFY_TEXT
    assert out["status"] == "answered"


async def test_support_returns_duplicate_without_drafting():
    ticket = {"id": 3, "title": "Webhook deliveries failing", "thread_id": "seed-3"}

    async def search(_msg):
        return ticket

    node = make_support_node(search=search)
    out = await node({"message": "webhooks keep failing"})
    assert out["duplicate"] == ticket
    assert out["status"] == "duplicate"
    assert support_route(out) == "duplicate_end"


async def test_support_without_duplicate_goes_to_draft():
    async def search(_msg):
        return None

    node = make_support_node(search=search)
    out = await node({"message": "something new is broken"})
    assert out["duplicate"] is None
    assert support_route(out) == "draft"


async def test_draft_node_produces_structured_draft_and_writes_nothing():
    node = make_draft_node(
        structured_call=await _structured_returning(
            TicketDraft(title="Login loop", description="login loops", priority="medium")
        )
    )
    out = await node({"message": "login loops forever"})
    assert out["draft"] == {
        "title": "Login loop",
        "description": "login loops",
        "priority": "medium",
    }
    assert out["status"] == "pending_approval"
    assert "ticket" not in out
