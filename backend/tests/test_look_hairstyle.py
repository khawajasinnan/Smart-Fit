"""Phase 8 (24 Nov 2026): "Complete your look": hairstyles on the try-on's whole-body picture, the
outfit and everything outside the head window untouched."""

from types import SimpleNamespace as P

import numpy as np

from services.hairstyle.full_body import enlarge, head_window, lay_back


def _pose(w, h):
    pts = [P(x=0.5, y=0.5) for _ in range(33)]
    pts[0] = P(x=0.5, y=0.12)  # nose
    pts[7], pts[8] = P(x=0.47, y=0.12), P(x=0.53, y=0.12)  # ears
    pts[11], pts[12] = P(x=0.42, y=0.2), P(x=0.58, y=0.2)  # shoulders
    return pts


def test_the_window_holds_head_shoulders_and_room_for_long_hair():
    w, h = 1536, 2048
    x0, y0, x1, y1 = head_window(_pose(w, h), w, h)
    nose_x, nose_y, shoulders = 0.5 * w, 0.12 * h, 0.16 * w
    assert x0 < nose_x - shoulders and x1 > nose_x + shoulders  # wider than the shoulders
    assert y0 < nose_y - 0.9 * shoulders  # room above the head
    assert y1 > 0.2 * h + 0.5 * shoulders  # below the shoulders, for long hair
    assert y1 < h * 0.6  # never the whole picture: the outfit below stays out of it
    assert head_window(_pose(w, h)[:10], w, h) is None  # no shoulders found


def test_the_window_is_enlarged_for_the_hair_transfer():
    crop = np.zeros((300, 240, 3), np.uint8)
    assert max(enlarge(crop).shape[:2]) == 1600


def test_only_the_window_changes_and_it_fades_in():
    full = np.full((1000, 800, 3), 50, np.uint8)
    window = (200, 100, 600, 500)
    drawn = np.full((1600, 1600, 3), 200, np.uint8)  # the window with its new hair, enlarged
    out = lay_back(full, window, drawn)
    assert (out[600:] == 50).all() and (out[:, :150] == 50).all()  # outside the window: the try-on itself
    assert out[300, 400, 0] == 200  # inside: the new picture
    assert 50 < out[102, 400, 0] < 200  # its edge fades into the picture (no seam)


def test_an_eastern_outfit_favours_neat_styles_with_a_reason():
    from services.hairstyle.personal_fit import outfit_style, personal_fit
    from services.hairstyle.shape_classifier import StyleFeatures

    assert outfit_style("White Plain Kameez Shalwar, kameez shalwar") == "eastern"
    assert outfit_style("Embroidered Sherwani") == "formal" and outfit_style("2 Piece Lawn Suit") == "casual"
    neat = StyleFeatures(gender="male", length="short", bangs=False, wavy=False, top_volume=0.2, side_width=1.2)
    delta, why = personal_fit(neat, None, None, None, "White Plain Kameez Shalwar")
    assert delta > 0 and "eastern outfit" in why[0]


def test_no_fade_where_the_window_meets_the_pictures_own_edge():
    full = np.full((400, 300, 3), 50, np.uint8)
    out = lay_back(full, (0, 0, 300, 200), np.full((200, 300, 3), 200, np.uint8))
    assert out[0, 150, 0] == 200 and out[100, 0, 0] == 200
