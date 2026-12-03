"""Hairstyle suggestions by an AI stylist (2 Dec 2026, the user: "the hairstyle suggestion is too bad";
chose NVIDIA's open Nemotron vision model + the rules as the fallback).

The rules (main.rank: face shape, the hair the user can wear today, texture, occasion, outfit) order
the catalog; Nemotron Super VL (open weights, the project's NVIDIA key, the same model as the stylist
chat) then LOOKS at the face photo with those measurements and picks the styles that suit this person,
with one short reason each. Anything it answers that isn't a catalog style is ignored; no key, a
timeout or an unreadable answer means the rules' own order (never an error for the user).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re

import cv2
import httpx
import numpy as np

from shared import nvidia_client
from shared.config import settings

logger = logging.getLogger("smartfit.hairstyle.ai_stylist")

TIMEOUT_SECONDS = 25.0
PHOTO_SIDE = 768


def _photo_part(img_bgr: np.ndarray) -> dict:
    h, w = img_bgr.shape[:2]
    f = min(1.0, PHOTO_SIDE / max(h, w))
    small = cv2.resize(img_bgr, (round(w * f), round(h * f)), interpolation=cv2.INTER_AREA) if f < 1 else img_bgr
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise ValueError("photo not encodable")
    return nvidia_client.image_part("image/jpeg", base64.b64encode(buf.tobytes()).decode())


def build_prompt(styles: list[dict], count: int, facts: dict) -> str:
    lines = "\n".join(f'- {s["id"]}: {s["name"]} ({s["traits"]})' for s in styles)
    known = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in facts.items() if v)
    return (
        "You are an experienced hair stylist in Pakistan. Look at the person in the photo: their face shape, "
        "forehead, jawline, cheekbones, hairline, hair density and texture, and their overall look. "
        f"Measured from the photo: {known or 'nothing extra'}.\n"
        f"Choose the {count} hairstyles from this list that would suit THIS person best, best first. "
        "Prefer styles they could realistically get from their current hair, and give variety (not "
        "several near-identical cuts). Only use ids from the list.\n"
        f"{lines}\n"
        'Answer with JSON only: {"picks": [{"id": "style id", "why": "one short sentence, about this '
        'person\'s face, in simple English"}]}'
    )


def parse_picks(text: str, allowed: set[str], count: int) -> list[tuple[str, str]]:
    match = re.search(r"\{.*\}", text or "", re.S)
    if not match:
        return []
    try:
        picks = json.loads(match.group(0)).get("picks") or []
    except (ValueError, AttributeError):
        return []
    out: list[tuple[str, str]] = []
    for p in picks:
        if not isinstance(p, dict):
            continue
        sid, why = str(p.get("id") or "").strip(), " ".join(str(p.get("why") or "").split())[:160]
        if sid in allowed and sid not in {s for s, _ in out}:
            out.append((sid, why))
        if len(out) == count:
            break
    return out


def pick(img_bgr: np.ndarray, styles: list[dict], count: int, facts: dict) -> list[tuple[str, str]]:
    """[(style id, why)] chosen by the AI stylist, at most `count`; [] when it can't help. Synchronous (the
    hairstyle service runs it in a worker thread)."""
    if not (settings.hairstyle_ai_stylist and nvidia_client.configured() and styles):
        return []

    async def ask() -> str:
        async with httpx.AsyncClient() as client:
            messages = [{"role": "user", "content": [
                {"type": "text", "text": build_prompt(styles, count, facts)}, _photo_part(img_bgr)]}]
            return await nvidia_client.chat_completion(client, messages, max_tokens=600, temperature=0.2,
                                                       timeout=TIMEOUT_SECONDS)

    try:
        answer = asyncio.run(ask())
    except (nvidia_client.NvidiaError, ValueError) as exc:
        logger.info("AI stylist skipped: %s", exc)
        return []
    picks = parse_picks(answer, {s["id"] for s in styles}, count)
    logger.info("AI stylist picked %s", [s for s, _ in picks])
    return picks
