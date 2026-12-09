import time
from pathlib import Path

from psycopg_pool import AsyncConnectionPool

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


class Database:
    def __init__(self, conninfo: str, min_size: int = 1, max_size: int = 10):
        self.pool = AsyncConnectionPool(conninfo, min_size=min_size, max_size=max_size, open=False)

    async def connect(self) -> None:
        await self.pool.open()
        await self.pool.wait()
        await self.init_schema()

    async def close(self) -> None:
        await self.pool.close()

    async def init_schema(self) -> None:
        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        async with self.pool.connection() as conn:
            await conn.execute(sql)

    async def fetchone(self, query: str, params: tuple = ()):
        async with self.pool.connection() as conn:
            cur = await conn.execute(query, params)
            return await cur.fetchone()

    async def fetchall(self, query: str, params: tuple = ()):
        async with self.pool.connection() as conn:
            cur = await conn.execute(query, params)
            return await cur.fetchall()

    async def execute(self, query: str, params: tuple = ()):
        async with self.pool.connection() as conn:
            await conn.execute(query, params)


async def record_run(
    db: Database,
    *,
    thread_id: str,
    route: str,
    latency_ms: int,
    status: str,
    error: str | None = None,
) -> None:
    await db.execute(
        "INSERT INTO runs (thread_id, route, latency_ms, status, error) VALUES (%s, %s, %s, %s, %s)",
        (thread_id, route, latency_ms, status, error),
    )


def elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)
