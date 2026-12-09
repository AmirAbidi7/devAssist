"""Ingestion: python -m app.ingest ./docs [--force]

Splits Markdown by heading, embeds chunks locally, and stores them in
pgvector. Unchanged files (same sha256) are skipped; changed files have
their chunks replaced. Never calls an LLM, so it is safe in CI.
"""

import argparse
import asyncio
import hashlib
import re
from pathlib import Path

from app.config import get_settings
from app.db import Database
from app.embeddings import Embedder, FastEmbedEmbedder
from app.retrieval import vector_literal

_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
MIN_CHUNK_CHARS = 20


def split_markdown(text: str) -> list[tuple[str, str]]:
    """Split by heading. Returns (heading, body) pairs; preamble gets heading ''."""
    chunks: list[tuple[str, str]] = []
    heading = ""
    lines: list[str] = []
    title = ""

    def flush():
        body = "\n".join(lines).strip()
        if body:
            chunks.append((heading, body))

    for line in text.splitlines():
        m = _HEADING.match(line)
        if m and len(m.group(1)) == 1 and not title:
            title = m.group(2).strip()
            flush()
            heading = title
            lines = []
            continue
        if m:
            flush()
            heading = m.group(2).strip()
            lines = []
            continue
        lines.append(line)
    flush()

    # Prefix every chunk with the page title so a fragment keeps its context.
    out: list[tuple[str, str]] = []
    for heading, body in chunks:
        content = f"{title}\n\n{heading}\n\n{body}".strip() if title else body
        if len(content) >= MIN_CHUNK_CHARS:
            out.append((heading, content))
    return out


async def ingest_dir(
    db: Database,
    embedder: Embedder,
    docs_dir: Path,
    *,
    force: bool = False,
) -> dict[str, int]:
    counts = {"added": 0, "updated": 0, "skipped": 0, "chunks": 0}
    files = sorted(docs_dir.rglob("*.md"))

    for path in files:
        rel = path.relative_to(docs_dir).as_posix()
        raw = path.read_bytes()
        content_hash = hashlib.sha256(raw).hexdigest()

        row = await db.fetchone("SELECT id, content_hash FROM documents WHERE path = %s", (rel,))
        if row and row[1] == content_hash and not force:
            counts["skipped"] += 1
            continue

        pieces = split_markdown(raw.decode("utf-8"))
        embeddings = await embedder.embed([content for _h, content in pieces])

        async with db.pool.connection() as conn, conn.transaction():
            if row:
                document_id = row[0]
                await conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
                await conn.execute(
                    "UPDATE documents SET content_hash = %s, updated_at = now() WHERE id = %s",
                    (content_hash, document_id),
                )
                counts["updated"] += 1
            else:
                cur = await conn.execute(
                    "INSERT INTO documents (path, content_hash) VALUES (%s, %s) RETURNING id",
                    (rel, content_hash),
                )
                document_id = (await cur.fetchone())[0]
                counts["added"] += 1
            for i, ((_h, content), emb) in enumerate(zip(pieces, embeddings, strict=True)):
                await conn.execute(
                    """
                        INSERT INTO chunks (document_id, position, content, embedding)
                        VALUES (%s, %s, %s, %s::vector)
                        """,
                    (document_id, i, content, vector_literal(emb)),
                )
            counts["chunks"] += len(pieces)
    return counts


async def _main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Markdown docs into pgvector")
    parser.add_argument("docs_dir", nargs="?", default="./docs")
    parser.add_argument("--force", action="store_true", help="re-embed unchanged files")
    args = parser.parse_args()

    settings = get_settings()
    db = Database(settings.database_url)
    await db.connect()
    try:
        embedder = FastEmbedEmbedder(settings.embedding_model)
        counts = await ingest_dir(db, embedder, Path(args.docs_dir), force=args.force)
        print(
            f"ingest complete: added={counts['added']} updated={counts['updated']} "
            f"skipped={counts['skipped']} chunks={counts['chunks']}"
        )
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(_main())
