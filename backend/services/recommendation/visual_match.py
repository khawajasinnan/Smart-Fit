"""FashionCLIP takes part in the app's recommendations (1 Dec 2026, the user: "make FashionCLIP drive
recommendations"; until now it only ran in shadow and had pictures for 2 of 77 stores).

After the rules have filtered and the learned models have ranked (rank_candidates), each candidate's
PICTURE is scored:

    look     = cosine(request text, product picture)     what the user asked for, as FashionCLIP sees it
    loved    = mean cosine(product picture, pictures of products the user loved)    (when there are any)
    visual   = look + LOVED_SHARE * loved, turned into a 0..1 rank among this request's candidates

and the order becomes   final = (1 - w) * model score + w * visual   (w = settings.fashionclip_ranking_weight).

A rank among the candidates, not the raw cosine: FashionCLIP's cosines sit in a narrow band (about
0.15-0.35) that means nothing on its own, while "best picture match of these 40" does. Products without a
picture vector get the neutral 0.5, so a missing picture never sinks or lifts a product. The validator's
cap (a pick the second model rejects stays below 0.5) is kept. Pure numpy: unit-tested without the model.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

from shared.schemas.recommendation import ProductRecommendation

LOVED_SHARE = 0.5  # the loved-pictures similarity counts half as much as the request
NEUTRAL = 0.5  # a product without a picture vector
STRONG = 0.8  # a visual rank at least this high is named in "Why this pick?"
VISUAL_REASON = "Looks like what you asked for"
VALIDATOR_CAP = 0.49  # as ranker.rerank: a pick the second model rejects stays below the agreed ones


def ranks01(values: Mapping[str, float]) -> dict[str, float]:
    """Each value's rank among all of them as 0..1 (best = 1); ties share their average rank."""
    if not values:
        return {}
    ids = list(values)
    if len(ids) == 1:
        return {ids[0]: 1.0}
    arr = np.asarray([values[i] for i in ids], dtype=np.float64)
    order = arr.argsort(kind="stable")
    ranks = np.empty(len(arr))
    ranks[order] = np.arange(len(arr))
    for v in np.unique(arr):  # ties: average rank
        same = arr == v
        if same.sum() > 1:
            ranks[same] = ranks[same].mean()
    return {i: float(r / (len(arr) - 1)) for i, r in zip(ids, ranks)}


def visual_scores(ids: Sequence[str], positions: Mapping[str, int], matrix: np.ndarray,
                  query: np.ndarray | None, loved_ids: Sequence[str] = ()) -> dict[str, float]:
    """`look + LOVED_SHARE * loved` for each candidate that has a picture vector (rows of `matrix`,
    L2-normalised; `positions` maps a product id to its row). `query`: the request's text vector."""
    have = [i for i in ids if i in positions]
    if not have or matrix.ndim != 2 or matrix.shape[0] == 0:
        return {}
    rows = matrix[[positions[i] for i in have]]
    total = np.zeros(len(have))
    if query is not None and query.shape == (matrix.shape[1],):
        total += rows @ query
    loved_rows = [positions[i] for i in loved_ids if i in positions]
    if loved_rows:
        total += LOVED_SHARE * (rows @ matrix[loved_rows].T).mean(axis=1)
    if query is None and not loved_rows:
        return {}
    return {i: float(s) for i, s in zip(have, total)}


def blend(recs: list[ProductRecommendation], visual: Mapping[str, float],
          weight: float) -> list[ProductRecommendation]:
    """The recommendations re-ordered by `(1 - weight) * model + weight * visual rank`. The model score is
    the 0..1 the learned ranker gave (match_score / 99), or the list order when the rules ranked alone."""
    if not recs or not visual or weight <= 0:
        return recs
    vis = ranks01(visual)
    n = len(recs)
    scored: list[tuple[float, int, ProductRecommendation]] = []
    for pos, rec in enumerate(recs):
        learned = rec.ranking_model not in (None, "", "rules") and rec.match_score
        model = (rec.match_score / 99.0) if learned else 1.0 - pos / max(1, n - 1)
        v = vis.get(rec.id, NEUTRAL)
        score = (1 - weight) * model + weight * v
        if rec.validated is False:
            score = min(score, VALIDATOR_CAP)
        update: dict = {"visual_score": round(v, 3)}
        if learned:
            update["match_score"] = max(1, min(99, round(99 * score)))
            update["ranking_model"] = f"{rec.ranking_model}+fashionclip"
        if v >= STRONG and rec.id in visual:
            reasons = [r for r in (rec.match_reasons or []) if r != VISUAL_REASON]
            # after the model's own reasons but before a "Watch out" line
            watch = [r for r in reasons if r.startswith("Watch out")]
            rest = [r for r in reasons if not r.startswith("Watch out")]
            update["match_reasons"] = (rest[:3] + [VISUAL_REASON] + watch)[:5]
        scored.append((score, -pos, rec.model_copy(update=update)))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)  # ties keep the model's order
    return [r for _, _, r in scored]
