import pytest
from fastapi.testclient import TestClient

import services.recommendation.main as rec
from services.recommendation.fashionclip_shadow import build_app_query, compare_orders
from shared.schemas.recommendation import (
    ProductRecommendation,
    ScrapeRecommendResponse,
    UserProfileInput,
)


def test_app_query_uses_style_request_without_body_or_skin_attributes():
    profile = UserProfileInput(
        gender="female",
        style_preferences=["minimalist", "casual"],
        skin_tone="warm olive",
        body_type="hourglass",
        chest_cm=90,
    )
    query = build_app_query(
        "Show me a navy kurti",
        profile,
        {
            "gender": "female",
            "search_query": "navy kurti",
            "requested_colors": ["navy"],
            "occasion": "eid",
            "fit": "relaxed",
        },
    )

    assert "navy kurti" in query
    assert "minimalist, casual" in query
    assert "for a woman" in query
    assert "olive" not in query and "hourglass" not in query and "90" not in query


def test_shadow_comparison_measures_only_products_with_clip_scores():
    result = compare_orders(
        ["a", "b", "c", "not-indexed"],
        {"a": 0.1, "b": 0.9, "c": 0.3},
        top_n=2,
    )

    assert result.indexed_candidates == 3
    assert result.evaluated_top_n == 2
    assert result.top_n_overlap == 0.5
    assert result.kendall_tau == pytest.approx(-1 / 3)


def test_shadow_comparison_handles_no_indexed_candidates():
    result = compare_orders(["a"], {})

    assert result.indexed_candidates == 0
    assert result.top_n_overlap is None
    assert result.kendall_tau is None


def test_shadow_comparison_rejects_non_positive_top_n():
    with pytest.raises(ValueError, match="top_n must be positive"):
        compare_orders(["a"], {"a": 0.5}, top_n=0)


def test_app_shadow_runs_after_response_without_changing_results(monkeypatch):
    product = ProductRecommendation(
        id="outfitters:navy-kurti",
        brand="Outfitters",
        title="Navy Kurti",
        product_url="https://outfitters.com.pk/products/navy-kurti",
    )
    expected = ScrapeRecommendResponse(
        products=[product],
        search_query="navy kurti",
        brands_searched=["Outfitters"],
    )
    observed = []

    async def recommend_products(*_args, **_kwargs):
        return expected

    async def observe_shadow(products, user_message, profile, context):
        observed.append((products, user_message, profile, context))

    monkeypatch.setattr(rec.settings, "fashionclip_app_shadow_enabled", True)
    monkeypatch.setattr(rec, "recommend_products", recommend_products)
    monkeypatch.setattr(rec, "log_fashionclip_shadow", observe_shadow)

    with TestClient(rec.app) as client:
        response = client.post(
            "/recommend/app",
            json={"profile": {"gender": "female"}, "user_message": "navy kurti"},
        )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["products"]] == [product.id]
    assert len(observed) == 1
    assert observed[0][1] == "navy kurti"
