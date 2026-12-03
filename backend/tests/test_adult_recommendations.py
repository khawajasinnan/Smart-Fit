import asyncio
from datetime import date

from fastapi import BackgroundTasks
from starlette.requests import Request

import services.recommendation.main as rec
from shared.schemas.recommendation import (
    ScrapeRecommendRequest,
    ScrapeRecommendResponse,
    UserProfileInput,
)
from shared.taxonomy import (
    build_search_context,
    is_adult_only_product,
    product_matches_category,
    requires_adult_access,
    subcategory_of,
)


def _request(**headers: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/recommend/app",
            "query_string": b"",
            "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
        }
    )


def test_categories_cover_adult_underwear_swimwear_and_mens_vests():
    profile = UserProfileInput(gender="female")
    cases = {
        "show me bras": "bra",
        "I need a sports bra": "bra",
        "show me women's underwear": "underwear",
        "find boxer briefs": "underwear",
        "I want a bikini": "swimwear",
        "swimming costume": "swimwear",
        "men vest for daily wear": "men-vest",
        "west for men": "men-vest",
    }

    for message, expected in cases.items():
        context = build_search_context(profile, message, "", "", {})
        assert context["exact_category"] == expected, message


def test_product_matching_keeps_intimate_apparel_distinct_from_swimwear():
    assert product_matches_category("Wireless Cotton Bra", ["women"], "bras", "bra")
    assert product_matches_category("Men's Cotton Vest", ["male"], "vest", "men-vest")
    assert product_matches_category("Black Bikini Swimsuit", ["women"], "swimwear", "swimwear")
    assert not product_matches_category("Braided Crop Top", ["women"], "tops", "bra")

    assert subcategory_of("Wirefree Bra", "lingerie") == "bra"
    assert subcategory_of("Cotton Briefs", "underwear") == "underwear"
    assert is_adult_only_product("Wirefree Bra", "bras")
    assert is_adult_only_product("Cotton Briefs", "underwear")
    assert not is_adult_only_product("Black Bikini", "swimwear")
    assert requires_adult_access("bra")
    assert requires_adult_access("underwear")
    assert not requires_adult_access("swimwear")


def test_profile_age_boundary_is_calendar_accurate():
    today = date(2026, 6, 1)

    assert rec._is_adult_date_of_birth("2008-06-01", today)
    assert not rec._is_adult_date_of_birth("2008-06-02", today)
    assert not rec._is_adult_date_of_birth("2027-01-01", today)
    assert not rec._is_adult_date_of_birth(None, today)
    assert not rec._is_adult_date_of_birth("not-a-date", today)


def test_age_lookup_uses_the_authenticated_users_rls_profile(monkeypatch):
    client = object()
    monkeypatch.setattr(rec, "_client", client)
    calls = []

    async def select_as_user(actual_client, table, token, params):
        calls.append((actual_client, table, token, params))
        return [{"date_of_birth": "2000-01-01"}]

    monkeypatch.setattr(rec, "select_as_user", select_as_user)
    request = _request(
        **{
            "x-user-id": "12345678-1234-5678-1234-567812345678",
            "authorization": "Bearer user-session-token",
        }
    )

    assert asyncio.run(rec._is_adult_user(request))
    assert calls == [
        (
            client,
            "profiles",
            "user-session-token",
            {"select": "date_of_birth", "id": "eq.12345678-1234-5678-1234-567812345678"},
        )
    ]


def test_adult_recommendations_fail_closed_without_an_authenticated_profile(monkeypatch):
    async def denied(_request):
        return False

    async def should_not_recommend(*_args, **_kwargs):
        raise AssertionError("an underage or unknown-age user must not reach product ranking")

    monkeypatch.setattr(rec, "_is_adult_user", denied)
    monkeypatch.setattr(rec, "recommend_products", should_not_recommend)
    body = ScrapeRecommendRequest(
        profile=UserProfileInput(gender="female"),
        user_message="show me bras",
    )

    result = asyncio.run(rec.recommend_app(body, _request(), BackgroundTasks()))

    assert result.products == []
    assert "18 or older" in result.message


def test_swimwear_does_not_trigger_the_intimate_apparel_age_gate(monkeypatch):
    async def not_called(_request):
        raise AssertionError("swimwear keeps the existing age policy")

    async def recommend(_body, shown):
        assert shown == []
        return ScrapeRecommendResponse(products=[], search_query="swimwear", brands_searched=[])

    monkeypatch.setattr(rec, "_is_adult_user", not_called)
    monkeypatch.setattr(rec, "recommend_products", recommend)
    body = ScrapeRecommendRequest(
        profile=UserProfileInput(gender="female"),
        user_message="show me bikinis",
    )

    result = asyncio.run(rec.recommend_app(body, _request(), BackgroundTasks()))

    assert result.search_query == "swimwear"
