# DevAssist

A support and documentation assistant for a development team. A LangGraph
supervisor routes each message to a documentation agent or a support agent;
ticket creation requires human approval; reliability is measured with an
evaluation harness.

## Architecture

```mermaid
flowchart LR
    client[Client] --> api[FastAPI<br/>POST /chat]
    api --> sup[Supervisor<br/>structured routing]
    sup -->|docs| docs[Docs agent<br/>pgvector top-4, cited sources]
    sup -->|clarify| clarify[Clarify<br/>static response]
    sup -->|support| support[Support agent<br/>pg_trgm duplicate search]
    support -->|new issue| draft[Draft ticket]
    draft --> approval{Human approval<br/>LangGraph interrupt}
    approval -->|approve / edit| tickets[(tickets)]
    approval -->|reject| reject[rejected, nothing written]
    docs --> pg[(PostgreSQL + pgvector<br/>documents, chunks, runs)]
    support --> pg
    approval --> pg
    sup -. checkpointed state .-> pg
    api -. Groq primary, fallback on failure .-> groq[Groq API]
    docs -. local embeddings .-> emb[fastembed<br/>bge-small-en-v1.5]
```

Design decisions worth defending:

- **Refusal is code, not a prompt.** If no chunk clears the similarity
  threshold, the docs agent returns a refusal *without calling the model*.
  If the model abstains or cites nothing valid, that's also a refusal, so an
  `answered` response always has non-empty `sources`.
- **Sources come from our table, not the model's prose.** The model returns
  citation indices; file names are looked up by us.
- **Nothing is written before approval.** The draft node has no DB writes;
  the approval node `interrupt()`s, and the insert happens only after a
  human resumes it. Double approval is idempotent three layers deep:
  endpoint pre-check, `ON CONFLICT (thread_id) DO NOTHING`, and the
  `UNIQUE` constraint.
- **We own the retry budget.** Models are built with `max_retries=0`:
  3 attempts on 429/5xx/timeout with exponential backoff, then one attempt
  on the fallback model, then a typed `ModelUnavailable` recorded in `runs`.
- **Duplicate search is lexical (`pg_trgm`)** because the tickets table has
  no vector column. Calibrated threshold: true duplicates score 0.54+
  (`word_similarity`), unrelated issues ≤0.25; threshold is 0.40.
- **Threads are request handles, not conversations.** One thread = one
  request; reusing a pending/approved/rejected thread returns 409.
- **Retrieved text is data, never instructions** — chunks and ticket text are
  fenced in `<document>`/`<request>` tags with an explicit system rule. This
  is a mitigation, not a guarantee.

## Quickstart

Requires Docker. Copy the example env file and add a [Groq](https://console.groq.com)
API key (free tier is enough):

```bash
cp backend/.env.example backend/.env   # then set GROQ_API_KEY=...
docker compose up -d --build --wait
curl -s localhost:8000/health
```

Ask a documented question (returns the answer and source file):

```bash
curl -s -X POST localhost:8000/chat -H 'Content-Type: application/json' \
  -d '{"message":"How do I rotate an API key?"}'
```

Report a support issue — it drafts a ticket and pauses for approval:

```bash
RESP=$(curl -s -X POST localhost:8000/chat -H 'Content-Type: application/json' \
  -d '{"message":"the CSV export downloads an empty file"}')
TID=$(echo "$RESP" | python3 -c "import json,sys;print(json.load(sys.stdin)['thread_id'])")

curl -s -X POST "localhost:8000/threads/$TID/approval" \
  -H 'Content-Type: application/json' \
  -d '{"decision":"edit","edits":{"priority":"high"}}'
```

The pending draft survives an API restart (`docker compose restart api`);
approving the same thread twice returns the same ticket.

Local development (database still via Docker):

```bash
docker compose up -d db
cd backend
uv sync
uv run python -m app.ingest ./docs
uv run python -m app.seed
uv run uvicorn app.main:app --port 8000
```

## API

| Method | Path                     | Body                          | Result                                        |
| ------ | ------------------------ | ----------------------------- | --------------------------------------------- |
| POST   | `/chat`                  | `{message, thread_id?}`       | answer + sources, duplicate ticket, or pending draft |
| POST   | `/threads/{id}/approval` | `{decision, edits?}`          | created ticket or rejection                   |
| GET    | `/tickets`               |                               | ticket list                                   |
| GET    | `/health`                |                               | database status                               |

## Evaluation

30 deterministic cases in `backend/evals/cases.jsonl` (12 docs, 12 support,
6 unclear/out-of-scope), scored by code checks — no LLM judge:

```bash
cd backend
uv run python -m evals.run                    # full suite, ~5-6 minutes
uv run python -m evals.run --limit 3 --delay 0  # smoke test
```

The delay matters: the Groq free tier used here allows 8000 tokens/minute,
so the suite is paced rather than hammered into rate limits. The runner
never approves tickets, so `tickets` is untouched by eval runs.

Measured on 2026-12-13 (full run, `openai/gpt-oss-120b`, 30 cases, 0 errors):

| Metric | Result |
| ------ | ------ |
| Routing accuracy | 100% (30/30) |
| Source accuracy | 100% (10/10 docs cases expecting an answer) |
| Correct refusals | 100% (8/8: 2 docs refusals + 6 clarify) |
| Support outcome accuracy | 100% (12/12: 6 duplicates found, 6 drafts) |
| Latency median / p95 | 973 ms / 1485 ms |

## Tests and CI

```bash
cd backend
uv run ruff check app tests evals
uv run ruff format --check app tests evals
uv run pytest -q
```

Tests use fake models and a deterministic fake embedder — CI never calls a
real model (there is deliberately no `GROQ_API_KEY` in CI, so an accidental
live call fails fast). The ingestion test runs against a real Postgres with
pgvector when `DATABASE_URL` is set, as it is in CI.

## Layout

```
docker-compose.yml          db + one-shot init (ingest+seed) + api
backend/
  app/                      FastAPI app, graph, agents, ingestion
  docs/                     10 fictional documentation pages
  seed/tickets.json         10 fictional seed tickets
  evals/                    30 cases + runner
  tests/                    model-free tests (fakes + DB ingestion)
```

Stack: Python 3.12, FastAPI, LangGraph with the Postgres checkpointer,
PostgreSQL + pgvector, Groq (`openai/gpt-oss-120b` primary,
`openai/gpt-oss-20b` fallback, both via strict JSON-schema structured
output), local `bge-small-en-v1.5` embeddings via fastembed, pytest, ruff,
Docker Compose, GitHub Actions.

Out of scope: frontend, authentication, real Jira/GitHub integration,
cloud deployment.
