"""Which model answers the stylist chat (2 Dec 2026, the user's choice).

NVIDIA's Nemotron Super VL answers first (it also sees the photos sent in the chat). Gemini takes over
only when NVIDIA can't answer: no key, network error, timeout, rate limit, server error or an empty
reply. Both get the same system prompt and history, and write the same hidden tags ([MOOD],
[SMARTFIT_SEARCH], [SMARTFIT_OPEN]), so the rest of the service does not care which one answered.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from shared import nvidia_client
from shared.config import settings
from shared.schemas.chat import ChatRequest
from shared.schemas.errors import AppError
from services.chat_orchestrator import gemini_client
from services.chat_orchestrator.gemini_client import HISTORY_LIMIT, build_prompt_text
from services.chat_orchestrator.system_prompt import system_prompt_for

logger = logging.getLogger("smartfit.chat.llm")


class Reply(str):
    """The reply text, plus which model wrote it (shown in the chat response's `model`)."""

    model: str

    def __new__(cls, text: str, model: str) -> Reply:
        obj = super().__new__(cls, text)
        obj.model = model
        return obj


def build_messages(req: ChatRequest) -> list[dict[str, Any]]:
    """The OpenAI-style conversation: system prompt, recent history, then this turn with its photos."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt_for(req.stylist)}]
    messages += [
        {"role": "assistant" if turn.role == "model" else "user", "content": turn.text}
        for turn in req.history[-HISTORY_LIMIT:]
    ]
    text = build_prompt_text(req)
    if req.images:
        content: Any = [{"type": "text", "text": text}]
        content += [nvidia_client.image_part(img.mime_type, img.data_base64) for img in req.images]
    else:
        content = text
    messages.append({"role": "user", "content": content})
    return messages


async def generate_reply(client: httpx.AsyncClient, req: ChatRequest) -> Reply:
    if nvidia_client.configured():
        try:
            text = await nvidia_client.chat_completion(client, build_messages(req), max_tokens=2048)
            return Reply(text, settings.nvidia_chat_model)
        except nvidia_client.NvidiaError as exc:
            if not settings.gemini_api_key:
                raise _as_app_error(exc) from exc
            logger.warning("NVIDIA chat failed (%s %s), Gemini answers instead", exc.status, exc)
    elif not settings.gemini_api_key:
        raise AppError(503, "CONFIG_MISSING",
                       "The AI stylist isn't configured on the server yet (missing NVIDIA_API_KEY).")
    return Reply(await gemini_client.generate_reply(client, req), settings.gemini_model)


def _as_app_error(exc: nvidia_client.NvidiaError) -> AppError:
    if exc.status == 0 and "Timeout" in str(exc):
        return AppError(504, "UPSTREAM_TIMEOUT", "The AI stylist took too long to answer. Please try again.")
    if exc.status == 429:
        return AppError(429, "RATE_LIMITED",
                        "The AI stylist is a bit busy right now. Please wait about a minute and try again.",
                        headers={"Retry-After": "60"})
    if exc.status in (401, 403):
        return AppError(502, "UPSTREAM_AUTH", "The AI stylist's API key was rejected. Please tell the app admin.")
    if exc.status == 0:
        return AppError(503, "SERVICE_UNAVAILABLE", "Couldn't reach the AI stylist. Please try again.")
    return AppError(502, "UPSTREAM_ERROR", "The AI stylist had a problem. Please try again.")
