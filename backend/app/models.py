from pydantic import BaseModel, Field

# --- API -----------------------------------------------------------------


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    thread_id: str | None = None


class TicketOut(BaseModel):
    id: int
    title: str
    description: str
    priority: str
    status: str
    thread_id: str


class ChatResponse(BaseModel):
    status: str  # answered | pending_approval | duplicate
    thread_id: str
    route: str  # docs | support | clarify
    answer: str | None = None
    sources: list[str] = []
    refused: bool = False
    draft: dict | None = None
    ticket: dict | None = None


class HealthResponse(BaseModel):
    status: str
    database: str


# --- structured-output schemas (LLM contracts) ----------------------------


class DocsAnswer(BaseModel):
    answer: str = Field(description="Answer grounded only in the provided chunks")
    cited: list[int] = Field(description="Indices of chunks that support the answer")
