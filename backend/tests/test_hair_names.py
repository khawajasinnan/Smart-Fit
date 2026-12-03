"""Phase 7 (24 Nov 2026): real hairstyle names, unusable reference photos left out, and a face-structure
reading that explains each suggestion."""

import json

import pytest

from services.hairstyle import catalog as cat
from services.hairstyle.face_analysis import FaceFeatures, describe, feature_fit, limits
from services.hairstyle.shape_classifier import StyleFeatures
from services.hairstyle.style_names import DROPPED, STYLE_NAMES

INDEX = cat.CATALOG_DIR / cat.INDEX_NAME
GENERIC = ("Short straight cut", "Short wavy cut", "Long straight hair", "Long wavy hair", "Short textured cut",
           "Shoulder-length straight hair", "Long textured hair")


def test_names_and_drops_cover_every_reference_once():
    assert not set(STYLE_NAMES) & DROPPED
    for name, traits in STYLE_NAMES.values():
        words = set(name.lower().replace("(", " ").replace(")", " ").split())
        assert name and traits and not words & {"blonde", "brunette", "red", "black", "silver", "grey"}


@pytest.mark.skipif(not INDEX.exists(), reason="the hairstyle catalog is built locally (licence: not in git)")
def test_the_catalog_has_real_names_and_no_unusable_references():
    items = json.loads(INDEX.read_text(encoding="utf-8"))
    numbers = {cat.celeba_number(i["source"]) for i in items}
    assert numbers == set(STYLE_NAMES) | DROPPED  # every reference is either named or left out
    entries = cat.load_catalog()
    assert len(entries) == len(STYLE_NAMES)
    assert not any(e.name in GENERIC for e in entries) and all(e.traits for e in entries)
    assert not any(cat.celeba_number(e.source) in DROPPED for e in entries)


def _face(**kw):
    base = dict(forehead="average", jaw="average", chin="rounded", cheekbones="average", forehead_height="average",
                fringe=False, tilted=False, turned=False, hair_hidden=False)
    return FaceFeatures(**{**base, **kw})


def _style(**kw):
    base = dict(gender="female", length="medium", bangs=False, wavy=False, top_volume=0.2, side_width=1.2)
    return StyleFeatures(**{**base, **kw})


def test_the_face_is_described_only_where_it_stands_out():
    assert describe(_face()) == ["Balanced proportions"]
    words = describe(_face(forehead="broad", forehead_height="high", jaw="strong", chin="pointed",
                           cheekbones="prominent"))
    assert words == ["Broad forehead", "High hairline", "Prominent cheekbones", "Strong, wide jaw", "Pointed chin"]
    assert "Fringe over the forehead" in describe(_face(fringe=True, forehead_height=None))[0]


def test_each_feature_favours_the_styles_that_balance_it_with_a_reason():
    delta, why = feature_fit(_style(bangs=True), _face(forehead_height="high"))
    assert delta > 0 and "high forehead" in why[0]
    assert feature_fit(_style(bangs=True), _face(forehead_height="low"))[0] < 0  # a fringe hides a low forehead
    delta, why = feature_fit(_style(length="long"), _face(jaw="strong"))
    assert delta > 0 and "jawline" in why[0]
    delta, why = feature_fit(_style(length="short", side_width=1.6), _face(chin="pointed"))
    assert delta > 0 and "pointed chin" in why[0]
    assert feature_fit(_style(), None) == (0.0, [])


def test_the_photo_limits_are_said_plainly():
    assert "turned" in limits(_face(turned=True))[0]
    assert "tilted" in limits(_face(tilted=True))[0]
    hidden = limits(_face(hair_hidden=True))[0]
    assert "covered" in hidden and "replaces it" in hidden
    assert limits(_face()) == []
