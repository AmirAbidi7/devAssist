"""Supervisor: one structured-output call that picks the route.

This is deliberately not an LLM tool-calling loop: a single validated
decision keeps the routing metric honest and the 8-step cap enforceable.
"""

from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field


class RouteDecision(BaseModel):
    route: Literal["docs", "support", "clarify"] = Field(description="where to route the message")
    reason: str = Field(description="short reason, at most a few words")


SYSTEM_PROMPT = """You route support-chat messages for a development team.

- route "docs" when the user asks how something works or for information that belongs in product documentation.
- route "support" when the user reports a problem, a bug, or something not working and wants help.
- route "clarify" when the message is ambiguous, too vague to act on, or outside the scope of product documentation and support (including general chit-chat and unrelated topics).

When in doubt between docs and support, prefer docs for "how do I...?" questions and support for "X is broken" reports."""


def make_supervisor_node(*, structured_call, max_chars: int = 2000):
    async def supervisor_node(state: dict) -> dict:
        message = state["message"][:max_chars]
        decision = await structured_call(
            RouteDecision,
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=f"Message to route:\n<message>\n{message}\n</message>"),
            ],
        )
        return {"route": decision.route, "reason": decision.reason}

    return supervisor_node


def route_decision(state: dict) -> str:
    return state.get("route", "clarify")
