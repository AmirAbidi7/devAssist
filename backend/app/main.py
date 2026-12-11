import time
import uuid
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI, HTTPException, Request
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from app.agents.approval import insert_ticket, make_approval_node
from app.agents.clarify import make_clarify_node
from app.agents.docs import make_docs_node
from app.agents.draft import make_draft_node
from app.agents.supervisor import make_supervisor_node
from app.agents.support import make_support_node, search_duplicate, ticket_to_dict
from app.config import get_settings
from app.db import Database, elapsed_ms, record_run
from app.embeddings import FastEmbedEmbedder
from app.graph import build_graph
from app.llm import ModelUnavailable, call_structured, make_chat_model
from app.models import (
    ApprovalRequest,
    ApprovalResponse,
    ChatRequest,
    ChatResponse,
    HealthResponse,
    TicketOut,
)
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
        structured = partial(call_structured, primary_model=primary, fallback_model=fallback)
        docs_node = make_docs_node(
            embed_query=embedder.embed_one,
            retrieve=partial(retrieve_chunks, db, threshold=settings.similarity_threshold, limit=4),
            structured_call=structured,
        )
        app.state.graph = build_graph(
            supervisor_node=make_supervisor_node(
                structured_call=structured, max_chars=settings.message_max_chars
            ),
            docs_node=docs_node,
            clarify_node=make_clarify_node(),
            support_node=make_support_node(
                search=partial(search_duplicate, db, threshold=settings.duplicate_threshold)
            ),
            draft_node=make_draft_node(structured_call=structured),
            approval_node=make_approval_node(insert=partial(insert_ticket, db)),
            checkpointer=checkpointer,
        )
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
    # A thread with a pending (not yet approved) or rejected draft also cannot
    # be reused: one thread, one request.
    snapshot = await graph.aget_state(config)
    if snapshot.values.get("status") in ("pending_approval", "rejected"):
        raise HTTPException(status_code=409, detail="thread already used; start a new thread")
    start = time.perf_counter()
    try:
        result = await graph.ainvoke({"message": message, "thread_id": thread_id}, config)
    except GraphRecursionError as exc:
        await record_run(
            db,
            thread_id=thread_id,
            route="unknown",
            latency_ms=elapsed_ms(start),
            status="error",
            error=f"graph recursion limit: {exc}",
        )
        raise HTTPException(status_code=503, detail="request exceeded the step limit") from exc
    except ModelUnavailable as exc:
        await record_run(
            db,
            thread_id=thread_id,
            route="unknown",
            latency_ms=elapsed_ms(start),
            status="error",
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="model unavailable") from exc

    route = result.get("route", "docs")
    status = result.get("status", "answered")
    run_status = {"answered": "ok"}.get(status, status)
    await record_run(
        db, thread_id=thread_id, route=route, latency_ms=elapsed_ms(start), status=run_status
    )
    return ChatResponse(
        status=status,
        thread_id=thread_id,
        route=route,
        answer=result.get("answer"),
        sources=result.get("sources", []),
        refused=bool(result.get("refused", False)),
        draft=result.get("draft"),
        ticket=result.get("ticket") or result.get("duplicate"),
    )


@app.post("/threads/{thread_id}/approval", response_model=ApprovalResponse)
async def approval(thread_id: str, payload: ApprovalRequest, request: Request):
    settings = request.app.state.settings
    db: Database = request.app.state.db
    graph = request.app.state.graph
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": settings.max_graph_steps,
    }
    start = time.perf_counter()

    # Idempotency first: approving twice returns the same ticket. (Resuming a
    # finished thread in LangGraph is a silent no-op, so trusting the graph here
    # would report success while having done nothing.)
    row = await db.fetchone(
        "SELECT id, title, description, priority, status, thread_id "
        "FROM tickets WHERE thread_id = %s",
        (thread_id,),
    )
    if row:
        return ApprovalResponse(
            status="approved", thread_id=thread_id, ticket=TicketOut(**ticket_to_dict(row))
        )

    snapshot = await graph.aget_state(config)
    if not snapshot.interrupts:
        raise HTTPException(status_code=409, detail="no pending approval for this thread")

    draft = snapshot.values.get("draft") or {}
    # Validate BEFORE resuming: a bad edit must leave the interrupt pending so
    # the reviewer can retry, not consume the resume.
    if payload.decision == "reject" and payload.edits is not None:
        raise HTTPException(status_code=422, detail="edits are not allowed with reject")
    merged = dict(draft)
    if payload.edits:
        merged.update({k: v for k, v in payload.edits.model_dump().items() if v is not None})
    if payload.decision != "reject":
        if not str(merged.get("title", "")).strip():
            raise HTTPException(status_code=422, detail="title must not be empty")
        if not str(merged.get("description", "")).strip():
            raise HTTPException(status_code=422, detail="description must not be empty")
        if len(str(merged.get("description", ""))) > 4000:
            raise HTTPException(status_code=422, detail="description too long")
        if merged.get("priority") not in ("low", "medium", "high"):
            raise HTTPException(status_code=422, detail="priority must be low, medium or high")

    resume = {"decision": payload.decision, "ticket": merged}
    try:
        result = await graph.ainvoke(Command(resume=resume), config)
    except Exception as exc:
        await record_run(
            db,
            thread_id=thread_id,
            route="support",
            latency_ms=elapsed_ms(start),
            status="error",
            error=str(exc),
        )
        raise HTTPException(status_code=503, detail="approval failed") from exc

    status = result.get("status", "approved")
    await record_run(
        db,
        thread_id=thread_id,
        route="support",
        latency_ms=elapsed_ms(start),
        status=("rejected" if status == "rejected" else "approved"),
    )
    ticket = result.get("ticket")
    return ApprovalResponse(
        status=status,
        thread_id=thread_id,
        ticket=TicketOut(**ticket) if ticket else None,
    )


@app.get("/tickets", response_model=list[TicketOut])
async def list_tickets(request: Request, limit: int = 50):
    limit = max(1, min(limit, 200))
    rows = await request.app.state.db.fetchall(
        "SELECT id, title, description, priority, status, thread_id "
        "FROM tickets ORDER BY created_at DESC, id DESC LIMIT %s",
        (limit,),
    )
    return [
        TicketOut(id=r[0], title=r[1], description=r[2], priority=r[3], status=r[4], thread_id=r[5])
        for r in rows
    ]
