"""Cuts asked for in a search (the app's fit guide, 21 Nov 2026) and the t-shirt/sweatshirt mix-up."""

import pytest

from services.recommendation.cut_match import ENOUGH_IN_CUT, cut_filter, cut_message
from shared.schemas.recommendation import UserProfileInput
from shared.taxonomy import build_search_context, detect_fit, fit_match, product_matches_category


@pytest.mark.parametrize(
    ("text", "fit"),
    [
        ("oversized t-shirt", "oversized"),
        ("a boxy drop shoulder tee", "oversized"),
        ("slim fit t-shirt", "slim"),
        ("skinny jeans please", "slim"),
        ("slim jeans", "slim"),
        ("regular fit t-shirt", "regular"),
        ("straight fit jeans", "straight"),
        ("straight jeans", "straight"),
        ("wide leg jeans", "wide"),
        ("baggy jeans", "wide"),
        ("wide trousers", "wide"),
        ("a t-shirt for uni", None),
        ("a slim chance I find a kurta", None),  # "slim" alone is not a cut
        ("an irregular hem top", None),
    ],
)
def test_detect_fit(text, fit):
    assert detect_fit(text) == fit


def test_fit_match_says_the_cut_the_opposite_or_nothing():
    assert fit_match("Navy Oversized Graphic Tee", "oversized") == 1
    assert fit_match("Drop-Shoulder Cotton T-Shirt", "oversized") == 1
    assert fit_match("Slim Fit Crew Neck T-Shirt", "oversized") == -1
    assert fit_match("Basic Crew Neck T-Shirt", "oversized") == 0
    assert fit_match("Basic Skinny Jeans", "wide") == -1
    assert fit_match("Relaxed Fit Jeans", "wide") == 1
    assert fit_match("Light Blue Straight Fit Trouser-jean", "straight") == 1
    assert fit_match("Slim Straight Jeans", "straight") == 1  # states the cut: wins over "slim"
    assert fit_match("Irregular Stripe Tee", "regular") == 0  # whole words only


def _item(i, title):
    return {"id": f"b:{i}", "title": title, "tags": ["male"]}


def test_cut_filter_keeps_the_cut_and_never_the_opposite():
    raw = [_item(1, "Oversized Tee"), _item(2, "Boxy Fit Tee"), _item(3, "Drop Shoulder Tee"),
           _item(4, "Slim Fit Tee"), _item(5, "Basic Tee")]
    kept, ids, n = cut_filter(raw, "oversized")
    assert n == 3 >= ENOUGH_IN_CUT
    assert [p["id"] for p in kept] == ["b:1", "b:2", "b:3"]  # enough in the cut: only those
    assert ids == {"b:1", "b:2", "b:3"}


def test_cut_filter_tops_up_when_the_cut_is_scarce():
    raw = [_item(1, "Slim Fit Tee"), _item(2, "Oversized Tee"), _item(3, "Basic Tee"), _item(4, "Plain Tee")]
    kept, ids, n = cut_filter(raw, "oversized")
    assert n == 1
    assert [p["id"] for p in kept] == ["b:2", "b:3", "b:4"]  # the slim one is never shown
    assert ids == {"b:2"}


def test_no_cut_asked_changes_nothing():
    raw = [_item(1, "Slim Fit Tee")]
    assert cut_filter(raw, None) == (raw, set(), 0)


def test_cut_message():
    assert cut_message("oversized", 0, 6, "t-shirt").startswith("No oversized t-shirt in your size")
    assert cut_message("wide", 2, 6, "jeans").startswith("Only 2 wide-leg jeans")
    assert cut_message("wide", 6, 6, "jeans") is None
    assert cut_message(None, 0, 6, "jeans") is None


def test_search_context_carries_the_cut():
    ctx = build_search_context(UserProfileInput(gender="male"), "oversized t-shirt", "", "")
    assert ctx["fit"] == "oversized"
    assert ctx["exact_category"] == "t-shirt"
    assert build_search_context(UserProfileInput(gender="male"), "t-shirt", "", "")["fit"] is None


def test_a_sweatshirt_is_not_a_t_shirt():
    assert not product_matches_category("RAGLAN SWEATSHIRT", [], "", "t-shirt")
    assert not product_matches_category("Navy Blue Round Neck Sweat-Shirt", [], "", "t-shirt")
    assert product_matches_category("Navy Blue Basic Crew Neck T-Shirt", [], "", "t-shirt")
    assert product_matches_category("Graphic Tee", [], "", "t-shirt")
    assert product_matches_category("OVERSIZE CREW NECK GRAPHIC T SHIRT WHITE", [], "", "t-shirt")


def test_hoodies_and_button_shirts_are_not_t_shirts():
    # live results of 21 Nov 2026: "oversized t-shirt" showed drop-shoulder hoodies,
    # "regular fit t-shirt" showed classic-fit button shirts (their catalog category said t-shirt)
    assert not product_matches_category("DROP SHOULDER SOLID HOODIE", ["male"], "t-shirt", "t-shirt")
    assert not product_matches_category("Navy Printed Classic Fit Shirt", ["male"], "t-shirt", "t-shirt")
    assert not product_matches_category("Knit Sweater", [], "t-shirt", "t-shirt")
    assert not product_matches_category("DROP SHOULDER TEXTURED KNIT SHRUG", ["female"], "t-shirt", "t-shirt")
    assert not product_matches_category("Tee Shorts Regular Fit - Brown", ["male"], "t-shirt", "t-shirt")
