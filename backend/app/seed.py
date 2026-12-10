"""Seed tickets: python -m app.seed

Idempotent: tickets are keyed by thread_id (seed-1 .. seed-10), so re-running
inserts nothing.
"""

import asyncio
import json
from pathlib import Path

from app.config import get_settings
from app.db import Database

SEED_PATH = Path(__file__).resolve().parent.parent / "seed" / "tickets.json"


async def seed_tickets(db: Database) -> int:
    tickets = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    inserted = 0
    async with db.pool.connection() as conn:
        for t in tickets:
            cur = await conn.execute(
                """
                INSERT INTO tickets (title, description, priority, thread_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (thread_id) DO NOTHING
                """,
                (t["title"], t["description"], t["priority"], t["thread_id"]),
            )
            inserted += cur.rowcount or 0
    return inserted


async def _main() -> None:
    settings = get_settings()
    db = Database(settings.database_url)
    await db.connect()
    try:
        n = await seed_tickets(db)
        print(f"seed complete: inserted={n}")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(_main())
