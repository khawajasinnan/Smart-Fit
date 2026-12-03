"""Phase 1 (24 Nov 2026): "suggest me some croptop" came back as shalwar kameez. Women's Western
categories exist, the user's own words win, a category asked for is the only one shown, and an empty
category says so with the closest ones instead of showing something else."""

import asyncio

import pytest

import services.recommendation.main as rec
from shared.schemas.recommendation import ScrapeRecommendRequest, UserProfileInput
from shared.taxonomy import (
    build_search_context,
    product_conflicts_with_category,
    product_matches_category,
    subcategory_of,
)

WOMAN = UserProfileInput(gender="female")


def category_of(message, garment=None, chat=""):
    prefs = {"garment": garment} if garment else {}
    return build_search_context(WOMAN, message, "", chat, prefs)["exact_category"]


@pytest.mark.parametrize(("message", "expected"), [
    ("suggest me some croptop", "crop-top"),
    ("Suggest me some crop tops under Rs. 3000", "crop-top"),
    ("show cropped tops in black", "crop-top"),
    ("any tank tops?", "tank-top"),
    ("tube top for a party", "tube-top"),
    ("halter top please", "halter-top"),
    ("off shoulder top for dinner", "off-shoulder-top"),
    ("I need a blouse for office", "blouse"),
    ("bodysuit", "bodysuit"),
    ("I want western tops", "womens-top"),
    ("a black top for university", "womens-top"),
    ("show me skirts", "skirt"),
    ("western dresses for a date", "western-dress"),
    ("jumpsuit for brunch", "jumpsuit"),
    ("suggest a gharara for a wedding", "gharara"),
    ("palazzo pants", "palazzo"),
    ("dress pants for office", "trouser"),
])
def test_women_western_and_eastern_garments_are_recognised(message, expected):
    assert category_of(message) == expected


def test_the_users_own_words_beat_the_stylists_trigger():
    assert category_of("suggest me some croptop", garment="shalwar kameez") == "crop-top"
    # a follow-up that names no garment keeps the trigger's
    assert category_of("under 3000 please", garment="crop top") == "crop-top"


def test_top_as_a_word_is_not_always_a_garment():
    assert category_of("show me the top 5 kurtis") == "kurti"
    assert category_of("top picks for eid", chat="User: top brands?") != "womens-top"


@pytest.mark.parametrize(("title", "category", "ok"), [
    ("Alor Crop Top", "tops", True),
    ("Super Cropped T-Shirt", "tees", True),
    ("Cropped Shirt", "women top", True),
    ("Black Active Crop-Top", "woman tank tops", True),
    ("Crop Circles", "luxury pret", False),  # a print's name, not a crop top
    ("CROPPED BOXY FIT BUTTON UP CARDIGAN", "outerwear", False),
])
def test_crop_tops_are_matched_on_whole_words(title, category, ok):
    assert product_matches_category(title, ["women"], category, "crop-top") is ok


def test_eastern_sets_and_non_clothing_are_never_western_tops():
    assert product_conflicts_with_category("Isoga Saree & Crop Top", ["women", "saree"], "crop-top")
    assert product_conflicts_with_category("Embroidered Lawn 3pc Top", ["women"], "womens-top")
    assert not product_matches_category("TOP PROHD FILTER FINISH LOOSE POWDER", ["women"], "beauty", "womens-top")
    assert product_matches_category("RUFFLE TOP WITH TIE DETAIL", ["women"], "tops", "womens-top")
    assert product_matches_category("Halter Neck Dress", ["women"], "dresses", "western-dress")
    assert not product_matches_category("Halter Neck Dress", ["women"], "dresses", "halter-top")
    assert not product_matches_category("Slim Dress Pants", ["men"], "pants", "western-dress")


def test_eastern_dresses_and_store_categories_dont_fool_the_western_filter():
    # Pakistani stores call ready-to-wear suits "dresses"
    assert product_conflicts_with_category("RTW | DRESS", ["women", "shirt"], "western-dress")
    assert not product_matches_category("KIWI", ["women", "dress"], "dress", "western-dress")
    # the name says dress: filed under jumpsuits by the store, still not a jumpsuit
    assert not product_matches_category("Paneled Collar Dress", ["women", "jumpsuit"], "jumpsuit", "jumpsuit")
    assert product_matches_category("Arzan Jumpsuit", ["women"], "jumpsuit", "jumpsuit")
    # a name that names no garment: the store's category decides
    assert product_matches_category("Lahil", ["women", "tops"], "tops", "womens-top")
    assert category_of("Pakistani formal dresses") == "ladies-formal"
    assert category_of("eastern dress for eid") == "pret"


@pytest.mark.parametrize(("title", "category", "expected"), [
    ("Alor Crop Top", "tops", "crop-top"),
    ("Serene Embroidered Gharara Ensemble", "chamak dhamak", "gharara"),
    ("Isoga Saree & Crop Top", "saree", "saree"),
    ("Beige Tank Top", "tops", "tank-top"),
    ("Textured Skirt", "women skirt", "skirt"),
    ("RUFFLE TOP WITH TIE DETAIL", "tops", "womens-top"),
    ("Printed Lawn Kurti", "pret", "kurti"),
    ("TOP PROHD FILTER FINISH LOOSE POWDER", "beauty", None),
])
def test_each_product_has_its_own_garment_type(title, category, expected):
    assert subcategory_of(title, category) == expected


def _item(pid, title, category, price=2500):
    return {"id": pid, "brand": "Test", "title": title, "category": category, "price_pkr": price,
            "currency": "PKR", "image_url": "https://cdn.shopify.com/x.jpg",
            "product_url": f"https://shop.example/products/{pid}", "sizes": ["S", "M", "L"],
            "all_sizes": ["S", "M", "L"], "size_chart": {}, "colors": ["black"],
            "tags": ["female", *category.split(), "black"], "in_stock": True, "catalog_updated_at": None}


@pytest.fixture
def catalog(monkeypatch):
    items = [_item("crop-1", "Alor Crop Top", "tops"), _item("crop-2", "Super Cropped T-Shirt", "tees"),
             _item("sk-1", "Embroidered Lawn Shalwar Kameez", "three piece suit"),
             _item("sk-2", "Printed Kameez Shalwar 3pc", "pret"), _item("kurti-1", "Printed Lawn Kurti", "pret")]

    async def fake_catalog():
        return items

    monkeypatch.setattr(rec, "catalog_fallback_items", fake_catalog)
    monkeypatch.setattr(rec.settings, "learned_ranking_enabled", False)
    monkeypatch.setattr(rec.settings, "live_check_enabled", False)
    monkeypatch.setattr(rec, "_client", object())
    return items


def test_crop_tops_asked_for_are_the_only_products_shown(catalog):
    body = ScrapeRecommendRequest(profile=WOMAN, user_message="suggest me some croptop",
                                  dynamic_prefs={"garment": "shalwar kameez"}, max_products=6)
    result = asyncio.run(rec.recommend_products(body))
    assert {p.id for p in result.products} == {"crop-1", "crop-2"}


def test_an_empty_category_says_so_and_never_shows_something_else(catalog):
    body = ScrapeRecommendRequest(profile=WOMAN, user_message="show me tube tops", max_products=6)
    result = asyncio.run(rec.recommend_products(body))
    assert result.products == []
    assert "No tube top" in result.message and "crop tops" in result.message
