"""FashionCLIP in the app's ranking (services/recommendation/visual_match.py, 1 Dec 2026)."""

import numpy as np

from services.recommendation.visual_match import NEUTRAL, VISUAL_REASON, blend, ranks01, visual_scores
from shared.schemas.recommendation import ProductRecommendation


def rec(pid: str, score: int, model: str = "lightgbm+random_forest", validated: bool | None = True,
        reasons: list[str] | None = None) -> ProductRecommendation:
    return ProductRecommendation(id=pid, title=pid, brand="b", product_url=f"https://x.pk/products/{pid}",
                                 match_score=score, ranking_model=model,
                                 validated=validated, match_reasons=reasons or ["fits your budget"])


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_ranks_are_0_to_1_with_ties_shared():
    r = ranks01({"a": 0.1, "b": 0.3, "c": 0.3, "d": 0.5})
    assert r["a"] == 0 and r["d"] == 1 and r["b"] == r["c"] == 0.5


def test_the_picture_closest_to_the_request_scores_highest():
    matrix = np.stack([unit([1, 0, 0]), unit([0, 1, 0]), unit([1, 1, 0])])
    positions = {"red": 0, "blue": 1, "purple": 2}
    s = visual_scores(["red", "blue", "purple", "no_picture"], positions, matrix, unit([1, 0, 0]))
    assert s["red"] > s["purple"] > s["blue"] and "no_picture" not in s


def test_loved_pictures_lift_look_alikes():
    matrix = np.stack([unit([1, 0]), unit([0, 1]), unit([0.1, 1])])
    positions = {"a": 0, "b": 1, "loved": 2}
    query = unit([1, 1])  # equally close to a and b
    s = visual_scores(["a", "b"], positions, matrix, query, loved_ids=["loved"])
    assert s["b"] > s["a"]


def test_blend_moves_a_strong_picture_up_but_the_model_still_counts():
    recs = [rec("m1", 90), rec("m2", 85), rec("m3", 30)]
    visual = {"m1": 0.1, "m2": 0.3, "m3": 0.9}
    out = blend(recs, visual, 0.3)
    assert [r.id for r in out][0] == "m2"  # the 2nd model pick with a better picture overtakes the 1st
    assert out[-1].id == "m3"  # a weak model pick is not rescued by its picture alone
    assert all(r.ranking_model.endswith("+fashionclip") for r in out)
    assert out[0].visual_score is not None


def test_weight_zero_or_no_pictures_changes_nothing():
    recs = [rec("a", 90), rec("b", 80)]
    assert blend(recs, {"a": 0.1, "b": 0.9}, 0) == recs
    assert blend(recs, {}, 0.3) == recs


def test_a_product_without_a_picture_stays_neutral_and_a_rejected_one_stays_low():
    recs = [rec("a", 95, validated=False), rec("b", 70), rec("c", 70)]
    out = blend(recs, {"a": 1.0, "b": 0.2}, 0.3)
    by = {r.id: r for r in out}
    assert by["c"].visual_score == NEUTRAL
    assert by["a"].match_score <= 49  # the validator's cap holds even with the best picture
    assert out[-1].id == "a"


def test_a_strong_picture_match_is_named_before_a_watch_out():
    recs = [rec("a", 80, reasons=["fits your budget", "Watch out: above your usual price"]), rec("b", 70)]
    out = blend(recs, {"a": 0.9, "b": 0.1}, 0.3)
    a = next(r for r in out if r.id == "a")
    assert a.match_reasons == ["fits your budget", VISUAL_REASON, "Watch out: above your usual price"]


def test_rule_ranked_lists_blend_by_position():
    recs = [rec("first", 0, model="rules"), rec("second", 0, model="rules")]
    out = blend(recs, {"first": 0.0, "second": 1.0}, 0.6)
    assert [r.id for r in out] == ["second", "first"]
    assert out[0].ranking_model == "rules"  # nothing learned to relabel


def test_shopify_pictures_are_fetched_small_others_as_they_are():
    from services.recommendation.catalog_index import small_image_url

    assert small_image_url("https://cdn.shopify.com/s/files/1/x.jpg?v=1") == \
        "https://cdn.shopify.com/s/files/1/x.jpg?v=1&width=320"
    assert small_image_url("https://cdn.shopify.com/s/files/1/x.jpg").endswith("x.jpg?width=320")
    assert small_image_url("https://www.breakout.com.pk/x.jpg") == "https://www.breakout.com.pk/x.jpg"
