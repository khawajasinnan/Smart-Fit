"""One "your size" everywhere (22 Nov 2026): Home recommended a suit in the shopper's size, then the
try-on refused it as "sold out in L" because it worked the size out differently."""

import asyncio

from services.recommendation import size_match
from services.tryon import main as tryon
from shared.schemas.recommendation import UserProfileInput
from shared.size_estimate import standard_size

PROFILE = {"gender": "Woman", "usual_size": "M", "chest_cm": 104.0, "waist_cm": 90.0, "hip_cm": 110.0,
           "height_cm": 162.0, "weight_kg": 70.0}


def test_the_size_a_shopper_buys_comes_first_and_two_letters_mean_the_larger():
    assert standard_size("female", "M", 120, 110, 130) == "M"
    assert standard_size("female", "S-M") == "M"
    assert standard_size("male", None) is None
    assert standard_size("female", None, 104, 90, 110) == standard_size("woman", None, 104, 90, 110)


def test_recommendations_and_try_on_give_the_same_size(monkeypatch):
    rec = size_match.user_letter_size(UserProfileInput(**{k: v for k, v in PROFILE.items()}))

    async def rows(_client, table, params):
        assert table == "profiles" and "usual_size" in params["select"]
        return [PROFILE]

    monkeypatch.setattr(tryon, "service_select", rows)
    monkeypatch.setattr(tryon, "_client", object())
    uid = "3f1c2b7e-0000-4000-8000-000000000abc"
    assert asyncio.run(tryon._estimated_size(uid)) == rec == "M"
    no_usual = {**PROFILE, "usual_size": None}

    async def rows2(_client, table, params):
        return [no_usual]

    monkeypatch.setattr(tryon, "service_select", rows2)
    assert asyncio.run(tryon._estimated_size(uid)) == size_match.user_letter_size(UserProfileInput(**no_usual))
