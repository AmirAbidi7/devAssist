"""Support agent, part 1: duplicate search.

Lexical (pg_trgm) on purpose: the spec's tickets table has no vector column,
so embedding tickets would mean inventing schema. ``word_similarity`` is used
rather than plain ``similarity`` because a short user message matched against a
longer ticket description is exactly the case word_similarity is for.
"""

from collections.abc import Awaitable, Callable

from app.db import Database


def ticket_to_dict(row) -> dict:
    return {
        "id": row[0],
        "title": row[1],
        "description": row[2],
        "priority": row[3],
        "status": row[4],
        "thread_id": row[5],
    }


async def search_duplicate(db: Database, message: str, *, threshold: float) -> dict | None:
    rows = await db.fetchall(
        """
        SELECT id, title, description, priority, status, thread_id,
               word_similarity(%s, title || ' ' || description) AS score
        FROM tickets
        WHERE word_similarity(%s, title || ' ' || description) >= %s
        ORDER BY score DESC
        LIMIT 1
        """,
        (message, message, threshold),
    )
    if not rows:
        return None
    return ticket_to_dict(rows[0])


def make_support_node(*, search: Callable[[str], Awaitable[dict | None]]):
    async def support_node(state: dict) -> dict:
        duplicate = await search(state["message"])
        if duplicate is not None:
            return {
                "route": "support",
                "duplicate": duplicate,
                "ticket": duplicate,
                "status": "duplicate",
            }
        return {"route": "support", "duplicate": None}

    return support_node


def support_route(state: dict) -> str:
    return "duplicate_end" if state.get("duplicate") else "draft"
