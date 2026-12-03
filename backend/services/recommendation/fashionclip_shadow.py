"""Comparison helpers for FashionCLIP shadow evaluation."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

from shared.schemas.recommendation import UserProfileInput


@dataclass(frozen=True)
class ShadowMetrics:
    indexed_candidates: int
    evaluated_top_n: int
    top_n_overlap: float | None
    kendall_tau: float | None


def build_app_query(user_message: str, profile: UserProfileInput, context: dict) -> str:
    """Build a visual-style query without body measurements or skin attributes."""
    gender = (context.get("gender") or profile.gender or "").strip().lower()
    person = {"male": "for a man", "female": "for a woman"}.get(gender)
    colors = context.get("requested_colors") or []
    parts = [
        user_message[:400],
        context.get("search_query"),
        context.get("occasion"),
        context.get("fit"),
        ", ".join(str(color) for color in colors if color),
        ", ".join(profile.style_preferences[:4]),
        person,
    ]
    unique: list[str] = []
    seen: set[str] = set()
    for part in parts:
        text = " ".join(str(part or "").split())
        key = text.casefold()
        if text and key not in seen:
            unique.append(text)
            seen.add(key)
    return ", ".join(unique) or "clothing outfit"


def compare_orders(
    baseline_ids: Sequence[str],
    clip_scores: Mapping[str, float],
    *,
    top_n: int = 5,
) -> ShadowMetrics:
    """Measure order changes only among baseline results with valid CLIP scores."""
    if top_n < 1:
        raise ValueError("top_n must be positive")

    baseline = list(
        dict.fromkeys(
            product_id
            for product_id in baseline_ids
            if product_id in clip_scores and math.isfinite(clip_scores[product_id])
        )
    )
    if not baseline:
        return ShadowMetrics(0, 0, None, None)

    clip_order = sorted(baseline, key=lambda product_id: clip_scores[product_id], reverse=True)
    count = min(top_n, len(baseline))
    baseline_top = set(baseline[:count])
    clip_top = set(clip_order[:count])
    overlap = len(baseline_top & clip_top) / count

    if len(baseline) < 2:
        tau = None
    else:
        clip_positions = {product_id: i for i, product_id in enumerate(clip_order)}
        discordant = sum(
            clip_positions[left] > clip_positions[right]
            for i, left in enumerate(baseline)
            for right in baseline[i + 1 :]
        )
        pairs = len(baseline) * (len(baseline) - 1) / 2
        tau = 1 - (2 * discordant / pairs)

    return ShadowMetrics(len(baseline), count, overlap, tau)
