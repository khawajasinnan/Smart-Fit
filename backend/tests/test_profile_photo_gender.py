"""2 Dec 2026, the user: the profile photo must show the gender the profile is set to."""

import httpx
import numpy as np

import services.cv_analysis.main as cv
from services.cv_analysis.hrnet import KEYPOINT_NAMES, Keypoint


def _points():
    pos = {"nose": (0.5, 0.15), "left_eye": (0.52, 0.13), "right_eye": (0.48, 0.13), "left_ear": (0.55, 0.14),
           "right_ear": (0.45, 0.14), "left_shoulder": (0.62, 0.28), "right_shoulder": (0.38, 0.28)}
    return [Keypoint(*pos[n], 0.9) if n in pos else None for n in KEYPOINT_NAMES]


def _answer(monkeypatch, label, available=True):
    seen = []

    def fake_post(url, timeout, json):
        seen.append((url, json["kind"]))
        return httpx.Response(200, json={"label": label, "probability": 0.99, "available": available})

    monkeypatch.setattr(cv.httpx, "post", fake_post)
    return seen


IMG = np.full((800, 600, 3), 128, np.uint8)


def test_a_sure_man_for_a_female_profile_is_refused(monkeypatch):
    seen = _answer(monkeypatch, "man")
    v = cv.photo_matches_gender(IMG, _points(), "Female")
    assert v is not None and not v.ok and v.code == "GENDER_MISMATCH" and "looks like a man" in v.message
    assert seen and seen[0][0].endswith("/gender/check") and seen[0][1] == "face"


def test_a_match_an_unsure_model_or_no_model_lets_it_through(monkeypatch):
    _answer(monkeypatch, "woman")
    assert cv.photo_matches_gender(IMG, _points(), "Female") is None
    _answer(monkeypatch, None)
    assert cv.photo_matches_gender(IMG, _points(), "Male") is None
    _answer(monkeypatch, "woman", available=False)
    assert cv.photo_matches_gender(IMG, _points(), "Male") is None


def test_no_gender_or_no_head_means_no_check(monkeypatch):
    seen = _answer(monkeypatch, "man")
    assert cv.photo_matches_gender(IMG, _points(), None) is None
    assert cv.photo_matches_gender(IMG, [None] * len(KEYPOINT_NAMES), "Female") is None
    assert not seen


def test_the_service_being_down_never_blocks(monkeypatch):
    def down(*a, **k):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(cv.httpx, "post", down)
    assert cv.photo_matches_gender(IMG, _points(), "Female") is None
