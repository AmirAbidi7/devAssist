"""DB-backed ingestion test. Runs only when DATABASE_URL is set (CI sets it);
uses the deterministic FakeEmbedder, never a real embedding model download
or an LLM call.
"""

import os
import uuid

import pytest

from app.config import get_settings
from app.db import Database
from app.embeddings import FakeEmbedder
from app.ingest import ingest_dir

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set (DB tests run in CI)"
)


@pytest.fixture
async def db():
    settings = get_settings()
    database = Database(settings.database_url)
    await database.connect()
    yield database
    await database.close()


async def test_ingest_skips_unchanged_and_replaces_changed(db, tmp_path):
    run = uuid.uuid4().hex[:8]
    page = tmp_path / f"page-{run}.md"
    page.write_text(
        "# Title\n\nIntro paragraph with enough text.\n\n## Replacing\n\nVersion one body text here.\n",
        encoding="utf-8",
    )
    embedder = FakeEmbedder()
    try:
        first = await ingest_dir(db, embedder, tmp_path)
        assert first["added"] == 1 and first["chunks"] == 2

        second = await ingest_dir(db, embedder, tmp_path)
        assert second["skipped"] == 1 and second["chunks"] == 0

        page.write_text(
            "# Title\n\nIntro paragraph with enough text.\n\n## Replacing\n\nVersion two body text here.\n",
            encoding="utf-8",
        )
        third = await ingest_dir(db, embedder, tmp_path)
        assert third["updated"] == 1

        rows = await db.fetchall(
            "SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.document_id "
            "WHERE d.path = %s",
            (page.name,),
        )
        assert rows[0][0] == 2
    finally:
        await db.execute("DELETE FROM documents WHERE path = %s", (page.name,))
