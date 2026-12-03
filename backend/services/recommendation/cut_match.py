"""A cut asked for ("oversized t-shirt", "wide leg jeans"): the app's fit guide (21 Nov 2026).

The learned ranker orders products by itself, so a cut has to be applied to the candidates, not
as a score: pieces whose names state the cut come first, pieces stating the opposite cut are never
shown, and pieces that don't say are only a top-up when too few state it.
"""

from __future__ import annotations

from shared.taxonomy import FIT_LABELS, fit_match

# Fewer pieces than this in the asked cut: top up with ones whose names don't state a cut.
ENOUGH_IN_CUT = 3


def product_text(item: dict) -> str:
    tags = item.get("tags") or []
    tag_text = " ".join(tags) if isinstance(tags, list) else str(tags)
    return f"{item.get('title') or ''} {tag_text} {item.get('description') or ''}"


def cut_filter(raw: list[dict], fit: str | None) -> tuple[list[dict], set[str], int]:
    """(products to rank, ids of those in the asked cut, how many are in it)."""
    if not fit:
        return raw, set(), 0
    matched, unknown = [], []
    for item in raw:
        m = fit_match(product_text(item), fit)
        if m > 0:
            matched.append(item)
        elif m == 0:
            unknown.append(item)
    ids = {str(p.get("id")) for p in matched}
    if len(matched) >= ENOUGH_IN_CUT:
        return matched, ids, len(matched)
    return matched + unknown, ids, len(matched)


def cut_message(fit: str | None, in_cut: int, shown: int, garment: str) -> str | None:
    """What to tell the shopper when the asked cut is scarce (None: nothing to add)."""
    if not fit or not shown:
        return None
    label = FIT_LABELS.get(fit, fit)
    if in_cut == 0:
        return f"No {label} {garment} in your size right now, so these are the closest {garment} instead."
    if in_cut < shown:
        return f"Only {in_cut} {label} {garment} in your size right now; the rest are the closest matches."
    return None
