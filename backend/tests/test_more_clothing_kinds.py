"""29 Nov 2026: every-day kinds of clothes the search didn't know (joggers, tracksuits, sweatshirts,
leggings, nightwear, kameez) or got wrong ("denim jacket" searched jeans, "pathani suit" and
"night suit" searched men's two-piece suits)."""

import pytest

from shared.taxonomy import _detect_garment, product_matches_category, subcategory_of


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("show me black joggers", "joggers"),
        ("track pants for gym", "joggers"),
        ("I want a tracksuit", "tracksuit"),
        ("a grey sweatshirt", "sweatshirt"),
        ("leggings for yoga", "leggings"),
        ("night suit for women", "nightwear"),
        ("cotton pajamas for sleeping", "nightwear"),
        ("pathani suit for eid", "shalwar-kameez"),
        ("white kameez", "shalwar-kameez"),
        ("denim jacket", "jacket"),
        ("puffer jacket for winter", "jacket"),
        ("cargo pants", "trouser"),
        ("tuxedo for walima", "two-piece-suit"),
    ],
)
def test_the_kind_asked_for_is_understood(message, category):
    assert _detect_garment(message)[1] == category


def test_kurta_pajama_stays_eastern_wear():
    assert _detect_garment("kurta pajama for eid")[1] == "kurta-pajama"
    assert subcategory_of("Kurta Pajama White") == "kurta-pajama"
    assert not product_matches_category("Kurta Pajama", [], None, "nightwear")


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Printed Night Suit", "nightwear"),
        ("Cotton Night Dress", "nightwear"),
        ("Black Joggers", "joggers"),
        ("Fleece Tracksuit", "tracksuit"),
        ("Graphic Sweatshirt", "sweatshirt"),
        ("Ribbed Leggings", "leggings"),
        ("Floral Maxi Dress", "maxi-dress"),
    ],
)
def test_product_names_are_sorted_into_their_kind(title, kind):
    assert subcategory_of(title) == kind


def test_a_night_dress_is_not_a_western_dress_and_a_sweatshirt_not_a_t_shirt():
    assert not product_matches_category("Cotton Night Dress", [], None, "western-dress")
    assert product_matches_category("Summer Dress", [], None, "western-dress")
    assert not product_matches_category("Graphic Sweatshirt", [], None, "t-shirt")
    assert product_matches_category("Graphic Sweatshirt", [], None, "sweatshirt")


def test_the_new_local_stores_are_in_the_catalog_and_can_be_asked_for():
    from shared.feed_brands import BY_KEY
    from shared.taxonomy import _extract_brands

    for key in ("sajiero", "irongear", "bandana", "alay", "one-degree", "bodybrics", "eminent", "mtj", "darczila"):
        assert key in BY_KEY
    assert BY_KEY["sajiero"].audience == "women"
    assert _extract_brands("show me Irongear joggers") == ["Irongear"]
    assert _extract_brands("anything from bandana.pk") == ["Bandana"]
    assert "Bandana" not in _extract_brands("I want a red bandana")  # the headscarf, not the store
