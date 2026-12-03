"""Hairstyle suggestions by the AI stylist (2 Dec 2026, the user's choice: NVIDIA's vision model picks
from the rules' order; the rules alone when it can't help)."""

import numpy as np

import services.hairstyle.main as hair
from services.hairstyle import ai_stylist
from services.hairstyle.catalog import load_catalog


def test_only_catalog_styles_are_taken_once_each_up_to_the_count():
    allowed = {"a", "b", "c"}
    text = 'Sure! {"picks": [{"id": "b", "why": "  softens a square jaw "}, {"id": "zzz", "why": "x"}, ' \
           '{"id": "b", "why": "again"}, {"id": "a", "why": "adds height"}, {"id": "c", "why": "c"}]}'
    assert ai_stylist.parse_picks(text, allowed, 2) == [("b", "softens a square jaw"), ("a", "adds height")]
    assert ai_stylist.parse_picks("no json here", allowed, 3) == []
    assert ai_stylist.parse_picks('{"picks": "b"}', allowed, 3) == []


def test_the_prompt_lists_every_style_and_the_measurements():
    prompt = ai_stylist.build_prompt([{"id": "s1", "name": "Quiff", "traits": "short sides"}], 4,
                                     {"face_shape": "Oval", "occasion": None})
    assert "- s1: Quiff (short sides)" in prompt and "face shape: Oval" in prompt and "occasion" not in prompt
    assert '"picks"' in prompt and "4 hairstyles" in prompt


def test_the_ai_picks_lead_with_their_reasons_and_the_rules_fill_up(monkeypatch):
    catalog = [e for e in load_catalog() if e.features.gender == "male"]
    chosen = [catalog[-1].id, catalog[-2].id]  # the rules' LAST two: the AI's choice must still win
    monkeypatch.setattr(ai_stylist, "pick", lambda img, styles, count, facts: [(chosen[0], "suits your jaw"),
                                                                              (chosen[1], "")])
    img = np.zeros((64, 64, 3), np.uint8)
    picked = hair.stylist_rank(img, catalog, "Oval", "male", 4, facts={})
    assert [e.id for e, _, _ in picked[:2]] == chosen
    assert picked[0][2] == "suits your jaw" and picked[1][2]  # an empty reason falls back to the rules'
    assert len(picked) == 4 and len({e.id for e, _, _ in picked}) == 4


def test_without_the_ai_the_rules_decide(monkeypatch):
    catalog = [e for e in load_catalog() if e.features.gender == "male"]
    monkeypatch.setattr(ai_stylist, "pick", lambda *a: [])
    img = np.zeros((64, 64, 3), np.uint8)
    assert [e.id for e, _, _ in hair.stylist_rank(img, catalog, "Oval", "male", 4, facts={})] == \
        [e.id for e, _, _ in hair.rank(catalog, "Oval", "male", 4)]
