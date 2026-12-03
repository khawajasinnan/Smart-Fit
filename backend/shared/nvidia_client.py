"""NVIDIA's hosted models (build.nvidia.com, OpenAI-style chat API), 2 Dec 2026.

Used by the stylist chat (Nemotron Super VL first, Gemini as backup) and by the try-on, where the same
vision model checks each finished picture. The key stays on the server (NVIDIA_API_KEY), sent as a
header, never logged.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from shared.config import settings

logger = logging.getLogger("smartfit.nvidia")


class NvidiaError(Exception):
    """NVIDIA couldn't answer. `status` is the HTTP status (0 = network/timeout)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def configured() -> bool:
    return bool(settings.nvidia_api_key)


def image_part(mime_type: str, data_base64: str) -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{data_base64}"}}


async def chat_completion(
    client: httpx.AsyncClient,
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    max_tokens: int = 2048,
    temperature: float = 0.7,
    timeout: float | None = None,
    thinking: bool | None = None,
) -> str:
    """The reply text (the model's hidden reasoning is never returned). Raises NvidiaError."""
    if not configured():
        raise NvidiaError(0, "NVIDIA_API_KEY is not set")
    body: dict[str, Any] = {
        "model": model or settings.nvidia_chat_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "top_p": 0.9,
        "chat_template_kwargs": {"enable_thinking": settings.nvidia_thinking if thinking is None else thinking},
    }
    try:
        res = await client.post(
            f"{settings.nvidia_base_url.rstrip('/')}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {settings.nvidia_api_key}"},
            timeout=timeout or settings.nvidia_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise NvidiaError(0, type(exc).__name__) from exc
    if res.status_code != 200:
        try:
            detail = str(res.json().get("detail") or res.json().get("error") or "")[:200]
        except ValueError:
            detail = ""
        logger.warning("NVIDIA API error %s: %s", res.status_code, detail)
        raise NvidiaError(res.status_code, detail or f"HTTP {res.status_code}")
    try:
        choice = (res.json().get("choices") or [{}])[0]
    except ValueError as exc:
        raise NvidiaError(502, "unreadable answer") from exc
    text = ((choice.get("message") or {}).get("content") or "").strip()
    if choice.get("finish_reason") == "length":
        logger.warning("NVIDIA reply cut off by the token limit")
    if not text:
        raise NvidiaError(502, "empty answer")
    return text
