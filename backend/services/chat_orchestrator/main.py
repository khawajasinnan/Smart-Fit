"""AI stylist chat orchestrator — SRDS SFR-014..018, SF-UC-04.

Owns the Gemini conversation that used to run inside the Flutter app (with the
API key shipped in the app). The service is stateless: the app sends recent
history with each request, so any replica can answer.

POST /chat -> {reply, search, search_raw, mood, open, model}
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from shared.config import settings
from shared.schemas.chat import ChatRequest, ChatResponse
from shared.schemas.errors import ErrorEnvelope
from shared.taxonomy import _extract_budget
from shared.service_app import create_service_app
from services.chat_orchestrator.llm import generate_reply
from services.chat_orchestrator.tools import infer_open, parse_mood, parse_open, parse_reply

# "no budget limit" in the user's own words (Roman Urdu or English)
NO_LIMIT = re.compile(
    r"\b(?:no|any|koi)\s+(?:budget|limit|price)\b"
    r"|\bbudget\s+(?:nahi|nahin|nai|koi\s+nahi|no\s+limit|any|open|unlimited|kuch\s+bhi)\b"
    r"|\b(?:koi\s+limit\s+nahi|limit\s+nahi|jo\s+bhi\s+(?:price|budget|ho)|kitna\s+bhi|kuch\s+bhi\s+chalega"
    r"|price\s+(?:doesn'?t|does\s+not)\s+matter|no\s+limit|unlimited|any\s+price)\b",
    re.I,
)
ASK_BUDGET = "Budget kitna hai? PKR mein bata do (ya likh do \"koi limit nahi\")."
USER_LINES_FOR_BUDGET = 6  # the request being answered, not an old one from the start of the chat


def budget_given(req: ChatRequest) -> bool:
    """The user named a budget (or said there is none) in this message or their last few (2 Dec 2026, the
    user: "budgeting bhi puche chat mai": the stylist asked, but searched before the answer came)."""
    lines = [req.message, *[t.text for t in req.history if t.role == "user"][-USER_LINES_FOR_BUDGET:]]
    return any(_extract_budget(line) != (None, None) or NO_LIMIT.search(line or "") for line in lines)


_client: httpx.AsyncClient | None = None


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    global _client
    _client = httpx.AsyncClient()
    try:
        yield
    finally:
        await _client.aclose()
        _client = None


app = create_service_app(
    "chat-orchestrator",
    "SmartFit Chat Orchestrator",
    "AI stylist conversation, NVIDIA Nemotron first, Gemini as backup (SFR-014..018).",
    lifespan=lifespan,
    health_extra=lambda: {
        "nvidia_configured": bool(settings.nvidia_api_key),
        "gemini_configured": bool(settings.gemini_api_key),
        "model": settings.nvidia_chat_model if settings.nvidia_api_key else settings.gemini_model,
        "backup_model": settings.gemini_model if settings.nvidia_api_key and settings.gemini_api_key else None,
    },
)


@app.post(
    "/chat",
    response_model=ChatResponse,
    responses={429: {"model": ErrorEnvelope}, 502: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}},
)
async def chat(req: ChatRequest) -> ChatResponse:
    assert _client is not None, "lifespan not started"
    raw = await generate_reply(_client, req)
    _, mood = parse_mood(raw)
    _, screen = parse_open(raw)
    display, search, search_raw = parse_reply(raw)
    product_answer = search is not None
    if search is not None and not budget_given(req):
        # the budget comes first: hold the search, ask for it (the product search runs on the answer)
        search = search_raw = None
        if "budget" not in display.lower():
            display = f"{display} {ASK_BUDGET}".strip()
    if product_answer:
        screen = None  # a product answer shows products (or asks the budget), not a screen button
    elif screen is None:  # an app-help answer whose tag the model left out
        screen = infer_open(req.message)
    return ChatResponse(reply=display, search=search, search_raw=search_raw, mood=mood, open=screen,
                        model=getattr(raw, "model", settings.gemini_model))
