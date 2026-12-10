"""Clarify: a static response. A second model call to phrase
"could you clarify?" would add latency and cost for no measurable gain."""

CLARIFY_TEXT = (
    "I need a bit more detail to help with that. "
    "Could you rephrase, or tell me whether this is a documentation question "
    "or a problem you're seeing with the product?"
)


def make_clarify_node():
    async def clarify_node(state: dict) -> dict:
        return {
            "route": "clarify",
            "answer": CLARIFY_TEXT,
            "sources": [],
            "refused": False,
            "status": "answered",
        }

    return clarify_node
