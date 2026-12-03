"""Phase 6 (24 Nov 2026): a gharara came out as straight trousers. Each lower piece's cut is read from
its name, spelled out for the model, and shapes the area it may draw in."""

import numpy as np
import pytest

from services.tryon import person_keep as pk


@pytest.mark.parametrize(("name", "kind"), [
    ("Peplum Gharara Set (D-01)", "gharara"),
    ("Embroidered Kameez with Gharara and Dupatta", "gharara"),
    ("Midnight Opal Sharara And Cape Set", "sharara"),
    ("Bridal Lehenga Choli", "lehenga"),
    ("Blush Rose Silk Palazzo Co-Ord Set", "palazzo"),
    ("White Plain Kameez Shalwar", "shalwar"),
    ("Printed Shirt with Cigarette Pants", "straight"),
    ("3 Piece Lawn Suit", None),
])
def test_the_cut_is_read_from_the_name(name, kind):
    assert pk.bottom_type(name) == kind


def test_the_cut_is_spelled_out_once_in_the_caption():
    c = pk.bottom_caption("peplum gharara set", "gharara")
    assert "flare below the knee" in c and pk.bottom_caption(c, "gharara") == c
    assert pk.bottom_caption("lawn suit", None) == "lawn suit"


def _legs():
    parse = np.zeros((512, 384), np.uint8)
    parse[100:250, 140:244] = pk.UPPER
    parse[250:470, 150:180] = pk.LEFT_LEG
    parse[250:470, 205:235] = pk.RIGHT_LEG
    kp = np.zeros((18, 2))
    kp[pk.R_HIP], kp[pk.L_HIP] = (165, 250), (220, 250)
    kp[pk.R_ANKLE], kp[pk.L_ANKLE] = (165, 470), (220, 470)
    return parse, kp


def width(mask, y):
    cols = np.flatnonzero(mask[y])
    return int(cols[-1] - cols[0] + 1) if len(cols) else 0


def test_a_gharara_is_fitted_to_the_knee_and_flares_below_it():
    parse, kp = _legs()
    g = pk.leg_area(parse, kp, "gharara")
    knee, ankle = 330, 465
    assert width(g, ankle) > width(g, knee) + 0.25 * 384  # the wide flare at the hem
    straight = pk.leg_area(parse, kp, "straight")
    assert abs(width(straight, ankle) - width(straight, knee)) <= 2  # straight trousers stay straight
    assert width(g, knee) < width(pk.leg_area(parse, kp, "palazzo"), knee)  # fitted above the knee


def test_sharara_flares_from_the_hips_palazzo_is_wide_and_straight():
    parse, kp = _legs()
    sharara, palazzo = pk.leg_area(parse, kp, "sharara"), pk.leg_area(parse, kp, "palazzo")
    assert width(sharara, 300) < width(sharara, 400) < width(sharara, 465)  # widening all the way down
    assert abs(width(palazzo, 300) - width(palazzo, 465)) <= 2
    assert width(palazzo, 300) > width(pk.leg_area(parse, kp, "straight"), 300)
