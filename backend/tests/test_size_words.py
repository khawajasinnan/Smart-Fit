"""Sizes named in the chat (2 Dec 2026, the user's report: "3XL" in the chat still brought XL products)."""

import pytest

from shared.schemas.recommendation import UserProfileInput
from shared.taxonomy import _extract_size, build_search_context
from services.recommendation.live_check import DROP, _size_gone, apply_store_data


@pytest.mark.parametrize("text,size", [
    ("3xl", "XXXL"), ("3 XL chahiye", "XXXL"), ("size xxxl", "XXXL"), ("triple xl", "XXXL"),
    ("4xl", "4XL"), ("2xl", "XXL"), ("xxl", "XXL"), ("double xl", "XXL"),
    ("XL", "XL"), ("extra large", "XL"), ("x-large", "XL"),
    ("large", "L"), ("mera size m hai", "M"), ("small", "S"), ("xs", "XS"),
    ("kurta for eid", None), ("white shirt under 5000", None), ("what's new", None),
])
def test_size_words(text, size):
    assert _extract_size(text) == size


def test_the_users_words_beat_the_stylists_older_size():
    ctx = build_search_context(UserProfileInput(gender="Male"), "nahi, mujhe 3XL chahiye", "", "",
                               {"garment": "shirt", "size": "XL"})
    assert ctx["requested_size"] == "XXXL"
    ctx = build_search_context(UserProfileInput(gender="Male"), "shirt dikhao", "", "", {"size": "XL"})
    assert ctx["requested_size"] == "XL"


def test_live_check_drops_a_product_sold_out_in_the_users_size():
    from datetime import UTC, datetime

    from shared.schemas.recommendation import ProductRecommendation

    p = ProductRecommendation(id="s:1", brand="S", title="Tee", product_url="https://s.pk/products/tee",
                              recommended_size="X-Large", sizes=["L", "X-Large"])
    data = {"available": True, "options": [{"name": "Size"}],
            "variants": [{"available": True, "price": 250000, "options": ["Large"]},
                         {"available": False, "price": 250000, "options": ["X-Large"]}]}
    assert apply_store_data(p, data, datetime.now(UTC)) is DROP
    data["variants"][1]["available"] = True
    kept = apply_store_data(p, data, datetime.now(UTC))
    assert kept is not DROP and kept.price_pkr == 2500
    assert not _size_gone("Free Size", ["S"])  # a size that can't be read is never called gone


def test_the_live_check_reports_what_was_sold_out(monkeypatch):
    import asyncio

    import httpx

    from services.recommendation import live_check as lc
    from shared.schemas.recommendation import ProductRecommendation

    items = [ProductRecommendation(id=f"s:{i}", brand="S", title=f"Tee {i}", product_url=f"https://s.pk/products/{i}")
             for i in range(3)]

    async def fake_check(_polite, p):
        return lc.DROP if p.id == "s:1" else p

    monkeypatch.setattr(lc, "_check_one", fake_check)
    sold: list = []
    kept = asyncio.run(lc.live_check(httpx.AsyncClient(), items, 3, sold_out=sold))
    assert [p.id for p in kept] == ["s:0", "s:2"] and [p.title for p in sold] == ["Tee 1"]
