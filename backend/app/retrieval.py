from dataclasses import dataclass

from app.db import Database


def vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.8f}" for v in vec) + "]"


@dataclass
class RetrievedChunk:
    path: str
    content: str
    position: int
    similarity: float


async def retrieve_chunks(
    db: Database,
    embedding: list[float],
    *,
    threshold: float,
    limit: int = 4,
) -> list[RetrievedChunk]:
    lit = vector_literal(embedding)
    rows = await db.fetchall(
        """
        SELECT d.path, c.content, c.position,
               1 - (c.embedding <=> %s::vector) AS similarity
        FROM chunks c
        JOIN documents d ON d.id = c.document_id
        WHERE 1 - (c.embedding <=> %s::vector) >= %s
        ORDER BY c.embedding <=> %s::vector
        LIMIT %s
        """,
        (lit, lit, threshold, lit, limit),
    )
    return [
        RetrievedChunk(path=r[0], content=r[1], position=r[2], similarity=float(r[3])) for r in rows
    ]
