import time
import uuid
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI, HTTPException, Request
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.errors import GraphRecursionError

from app.agents.docs import make_docs_node
from app.config import get_settings
from app.db import Database, elapsed_ms, record_run
from app.embeddings import FastEmbedEmbedder
from app.graph import build_graph
from app.llm import ModelUnavailable, call_structured, make_chat_model
from app.models import ChatRequest, ChatResponse, HealthResponse
from app.retrieval import retrieve_chunks


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = Database(settings.database_url)
    await db.connect()
    app.state.db = db
    app.state.settings = settings

    embedder = FastEmbedEmbedder(settings.embedding_model)
    app.state.embedder = embedder

    api_key = settings.groq_api_key.get_secret_value() if settings.groq_api_key else ""
    primary = make_chat_model(
        settings.llm_model, api_key=api_key, timeout_s=settings.model_timeout_s
    )
    fallback = make_chat_model(
        settings.llm_fallback_model, api_key=api_key, timeout_s=settings.model_timeout_s
    )
    app.state.primary_model = primary
    app.state.fallback_model = fallback

    async with AsyncPostgresSaver.from_conn_string(settings.database_url) as checkpointer:
        await checkpointer.setup()
        docs_node = make_docs_node(
            embed_query=embedder.embed_one,
            retrieve=partial(retrieve_chunks, db, threshold=settings.similarity_threshold, limit=4),
            structured_call=partial(
                call_structured, primary_model=primary, fallback_model=fallback
            ),
        )
        app.state.graph = build_graph(docs_node=docs_node, checkpointer=checkpointer)
        yield
    await db.close()


app = FastAPI(title="DevAssist", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
async def health(request: Request):
    try:
        row = await request.app.state.db.fetchone("SELECT 1")
        if row is None:
            raise RuntimeError("no row")
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable: {exc}") from exc
    return HealthResponse(status="ok", database="ok")


@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request):
    settings = request.app.state.settings
    db: Database = request.app.state.db
    graph = request.app.state.graph

    thread_id = payload.thread_id or str(uuid.uuid4())
    message = payload.message.strip()[: settings.message_max_chars]

    # A thread is a request handle (design §10): a thread that already produced
    # a ticket cannot be reused for a new question.
    existing = await db.fetchone("SELECT id FROM tickets WHERE thread_id = %s", (thread_id,))
    if existing:
        raise HTTPException(
            status_code=409, detail="thread already has a ticket; start a new thread"
        )

    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": settings.max_graph_steps,
    }
    start = time.perf_counter()
    try:
        result = await graph.ainvoke({"message": message, "thread_id": thread_id}, config)
    except GraphRecursionError as exc:
        await record_run(
            db,
            thread_id=thread_id,
            route="docs",
            latency_ms=elapsed_ms(start),
            status="error",
            error=f"graph recursion limit: {exc}",
        )
        raise HTTPException(status_code=503, detail="request exceeded the step limit") from exc
    except ModelUnavailable as exc:
        await record_run(
            db,
            thread_id=thread_id,
            route="docs",
            latency_ms=elapsed_ms(start),
            status="error",
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="model unavailable") from exc

    route = result.get("route", "docs")
    await record_run(
        db, thread_id=thread_id, route=route, latency_ms=elapsed_ms(start), status="ok"
    )
    return ChatResponse(
        status=result.get("status", "answered"),
        thread_id=thread_id,
        route=route,
        answer=result.get("answer"),
        sources=result.get("sources", []),
        refused=bool(result.get("refused", False)),
    )
