from typing import Literal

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


class TicketEdits(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=4000)
    priority: Literal["low", "medium", "high"] | None = None


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    edits: TicketEdits | None = None


class ApprovalResponse(BaseModel):
    status: str  # approved | rejected
    thread_id: str
    ticket: TicketOut | None = None


# --- structured-output schemas (LLM contracts) ----------------------------


class DocsAnswer(BaseModel):
    answer: str = Field(description="Answer grounded only in the provided chunks")
    cited: list[int] = Field(description="Indices of chunks that support the answer")
