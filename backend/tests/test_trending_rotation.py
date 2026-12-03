"""Phase 2 (24 Nov 2026): "Trending for you" showed the same products every time. What the app showed
recently goes last, browsing rotates and mixes garment types, a request asked for keeps its order."""

import asyncio

import pytest

import services.recommendation.main as rec
from shared.schemas.recommendation import ProductRecommendation, ScrapeRecommendRequest, UserProfileInput


def _p(i, title="Printed Lawn Kurti", category="pret"):
    return ProductRecommendation(id=f"p{i}", brand=f"B{i % 7}", title=f"{title} {i}", category=category,
                                 price_pkr=3000, image_url="https://cdn.shopify.com/x.jpg",
                                 product_url=f"https://shop.example/products/p{i}", match_score=90 - i % 50)


def test_recently_shown_products_go_last_and_order_is_kept_for_a_request():
    ranked = [_p(i) for i in range(10)]
    out = rec.rotate(ranked, {"p0", "p1"}, None, 4)
    assert [p.id for p in out[:3]] == ["p2", "p3", "p4"]  # rank order, without the shown ones
    assert [p.id for p in out[-2:]] == ["p0", "p1"]  # still there, only when nothing new is left


def test_browsing_rotates_the_same_way_for_the_same_rotation_and_differently_otherwise():
    ranked = [_p(i) for i in range(100)]
    first = [p.id for p in rec.rotate(ranked, set(), 1, 10)[:10]]
    assert first == [p.id for p in rec.rotate(ranked, set(), 1, 10)[:10]]
    second = [p.id for p in rec.rotate(ranked, set(), 2, 10)[:10]]
    assert first != second
    assert len(set(first)) == 10
    # every pick comes from the best 10 x ROTATION_POOL
    assert all(int(pid[1:]) < 10 * rec.ROTATION_POOL for pid in first + second)


def test_one_garment_type_never_fills_the_browse_row():
    kinds = [("Alor Crop Top", "tops"), ("Printed Lawn Kurti", "pret"), ("Textured Skirt", "skirts"),
             ("Slim Fit Jeans", "jeans"), ("Beige Tank Top", "tops")]
    ranked = [_p(i, *kinds[0]) for i in range(40)] + [_p(i, *kinds[1 + i % 4]) for i in range(40, 80)]
    picks = rec.rotate(ranked, set(), 3, 8)[:8]
    assert sum("Crop Top" in p.title for p in picks) <= 2  # 40 crop tops ranked first, still only 2
    # with only two types, they share the row
    two = [_p(i, *kinds[0]) for i in range(40)] + [_p(i, *kinds[1]) for i in range(40, 80)]
    picks = rec.rotate(two, set(), 3, 8)[:8]
    assert sum("Crop Top" in p.title for p in picks) == 4


def _item(pid, title, category):
    return {"id": pid, "brand": f"Brand{pid}", "title": title, "category": category, "price_pkr": 2500,
            "currency": "PKR", "image_url": "https://cdn.shopify.com/x.jpg",
            "product_url": f"https://shop.example/products/{pid}", "sizes": ["S", "M", "L"],
            "all_sizes": ["S", "M", "L"], "size_chart": {}, "colors": ["black"],
            "tags": ["female", *category.split(), "black"], "in_stock": True, "catalog_updated_at": None}


@pytest.fixture
def catalog(monkeypatch):
    items = [_item(f"t{i}", f"Model {i} Top", "tops") for i in range(30)] + \
            [_item(f"k{i}", f"Printed Kurti {i}", "pret") for i in range(30)]

    async def fake_catalog():
        return items

    monkeypatch.setattr(rec, "catalog_fallback_items", fake_catalog)
    monkeypatch.setattr(rec.settings, "learned_ranking_enabled", False)
    monkeypatch.setattr(rec.settings, "live_check_enabled", False)
    monkeypatch.setattr(rec, "_client", object())
    return items


def _browse(**extra):
    body = ScrapeRecommendRequest(profile=UserProfileInput(gender="female"), max_products=10, **extra)
    return [p.id for p in asyncio.run(rec.recommend_products(body)).products]


def test_trending_for_you_changes_and_never_repeats_what_was_just_shown(catalog):
    first = _browse(rotation=1)
    assert len(first) == 10
    second = _browse(rotation=2, exclude_ids=first)
    assert not set(first) & set(second)  # 60 products: 10 new ones exist, so none repeats


def test_a_request_asked_for_skips_what_this_chat_already_showed(catalog):
    body = ScrapeRecommendRequest(profile=UserProfileInput(gender="female"), user_message="show me kurtis",
                                  max_products=5)
    first = [p.id for p in asyncio.run(rec.recommend_products(body)).products]
    body.exclude_ids = first
    again = [p.id for p in asyncio.run(rec.recommend_products(body)).products]
    assert first and not set(first) & set(again)
