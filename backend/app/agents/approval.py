"""Approval node: the human-in-the-loop pause.

``interrupt()`` re-runs this node on resume, so everything before it is pure
(no model calls, no writes). The ticket insert happens only after the resume
value arrives, i.e. after a human approved — and it is idempotent via
``ON CONFLICT (thread_id) DO NOTHING`` plus the unique constraint, so even a
crash between insert and checkpoint cannot create a second ticket.
"""

from collections.abc import Awaitable, Callable

from langgraph.types import interrupt

from app.agents.support import ticket_to_dict
from app.db import Database

_TICKET_COLS = "id, title, description, priority, status, thread_id"


async def insert_ticket(db: Database, *, thread_id: str, ticket: dict) -> dict:
    async with db.pool.connection() as conn:
        cur = await conn.execute(
            f"""
            INSERT INTO tickets (title, description, priority, thread_id)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (thread_id) DO NOTHING
            RETURNING {_TICKET_COLS}
            """,
            (ticket["title"], ticket["description"], ticket["priority"], thread_id),
        )
        row = await cur.fetchone()
        if row is None:  # lost a race / retry: the existing row is the answer
            cur = await conn.execute(
                f"SELECT {_TICKET_COLS} FROM tickets WHERE thread_id = %s", (thread_id,)
            )
            row = await cur.fetchone()
    return ticket_to_dict(row)


def make_approval_node(*, insert: Callable[..., Awaitable[dict]]):
    async def approval_node(state: dict) -> dict:
        draft = state["draft"]
        resume = interrupt({"draft": draft, "thread_id": state.get("thread_id")})
        decision = resume.get("decision")
        if decision == "reject":
            return {"status": "rejected", "decision": "reject", "ticket": None}
        ticket = await insert(thread_id=state["thread_id"], ticket=resume["ticket"])
        return {"status": "approved", "decision": decision, "ticket": ticket}

    return approval_node
