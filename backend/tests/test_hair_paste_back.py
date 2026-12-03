"""Hairstyle previews change only the hair, at the photo's own resolution (paste_back.py)."""

import cv2
import numpy as np

from services.hairstyle import paste_back as pb


def _landmarks(cx=400.0, cy=300.0, eye=60.0, mouth=70.0, angle=0.0):
    """68 dlib-style points: only the eyes (36-47) and mouth corners (48, 54) matter here."""
    lm = np.zeros((68, 2))
    lm[36:42] = (cx - eye / 2, cy)
    lm[42:48] = (cx + eye / 2, cy)
    lm[48] = (cx - 25, cy + mouth)
    lm[54] = (cx + 25, cy + mouth)
    if angle:
        r = np.deg2rad(angle)
        rot = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
        lm = (lm - (cx, cy)) @ rot.T + (cx, cy)
    return lm


def _photo(w=800, h=1000):
    rng = np.random.default_rng(1)
    img = cv2.GaussianBlur(rng.integers(0, 255, (h, w, 3), dtype=np.uint8), (0, 0), 3)
    return cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX)


def test_the_square_is_ffhqs_upright_for_a_level_face():
    quad = pb.ffhq_quad(_landmarks())
    ul, ll, lr, ur = quad
    side = 2 * max(60 * 2.0, 70 * 1.8)  # FFHQ: twice the larger of 2x eye distance, 1.8x eye-to-mouth
    assert np.allclose(ur - ul, (side, 0)) and np.allclose(ll - ul, (0, side))
    assert np.allclose(quad.mean(axis=0), (400, 300 + 70 * 0.1))  # centred a tenth of the way to the mouth


def test_a_tilted_face_gets_a_tilted_square():
    quad = pb.ffhq_quad(_landmarks(angle=15))
    top = quad[3] - quad[0]
    assert abs(np.degrees(np.arctan2(top[1], top[0])) - 15) < 0.5


def test_only_the_new_hair_comes_from_the_model_in_the_right_place():
    photo = _photo()
    quad = pb.ffhq_quad(_landmarks(angle=10))
    m = pb.aligned_to_photo(quad)
    aligned = cv2.warpAffine(photo, m, (1024, 1024), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP)
    gen = np.zeros((1024, 1024), np.uint8)
    gen[100:400, 200:800] = pb.HAIR  # the new hair
    none = np.zeros((1024, 1024), bool)
    out = pb.compose(photo, aligned, quad, gen, none, np.zeros(photo.shape[:2], np.uint8))
    changed = np.abs(out.astype(int) - photo.astype(int)).max(axis=2)
    hair = pb.to_photo((gen == pb.HAIR).astype(np.float32), quad, (photo.shape[1], photo.shape[0]))
    far = cv2.dilate((hair > 0).astype(np.uint8), np.ones((31, 31), np.uint8)) == 0
    assert (changed[far] == 0).all()  # away from the hair: the photo's own pixels, exactly
    inside = cv2.erode((hair > 0.99).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    assert inside.sum() > 1000 and changed[inside].mean() < 6  # the model's picture lands in place


def test_old_hair_that_goes_becomes_the_wall_never_the_models_background_or_the_face():
    """21 Nov 2026: a pale halo round the new hair (the model's background) and a tuft of old hair."""
    photo = np.full((1000, 800, 3), 200, np.uint8)  # grey wall
    photo[420:700, 300:500] = (190, 140, 120)  # face
    photo[250:420, 280:520] = (30, 25, 20)  # old hair, partly above the model's square
    labels = np.zeros((1000, 800), np.uint8)
    labels[250:420, 280:520] = pb.HAIR
    labels[420:700, 300:500] = 1  # face
    quad = pb.ffhq_quad(_landmarks(cx=400, cy=470, eye=60, mouth=70))  # its square starts at y 351, x 274
    aligned = np.full((1024, 1024, 3), 250, np.uint8)  # the model's own, paler background everywhere
    gen = np.zeros((1024, 1024), np.uint8)  # it drew no hair (a very short cut) and only background
    out = pb.compose(photo, aligned, quad, gen, np.zeros((1024, 1024), bool), labels)
    assert quad[:, 1].min() < 360 and quad[:, 0].min() < 290  # (360, 290) is inside the model's square
    assert np.abs(out[360, 290].astype(int) - 200).max() < 12  # old hair there is wall now: not 250, not dark
    assert np.abs(out[260, 290].astype(int) - 200).max() < 12  # also the part above the square
    assert (out[500, 400] == photo[500, 400]).all()  # the face is untouched


def test_the_head_box_is_3_to_4_and_inside_the_photo():
    quad = pb.ffhq_quad(_landmarks(cx=100, cy=120))  # a face near the top-left corner
    x0, y0, x1, y1 = pb.head_box(quad, (800, 1000))
    assert x0 >= 0 and y0 >= 0 and x1 <= 800 and y1 <= 1000
    assert abs((x1 - x0) / (y1 - y0) - 3 / 4) < 0.01
    small = pb.head_box(pb.ffhq_quad(_landmarks(eye=200, mouth=230)), (600, 500))  # a close-up
    assert small[3] - small[1] <= 500 and small[2] - small[0] <= 600


def test_the_old_hair_is_rebuilt_once_by_any_inpainter_on_a_crop_and_nothing_else_changes():
    """22 Nov 2026: Telea left a smooth, blurry patch of wall round the new hair; LaMa does it now,
    once per photo, through the same call (a stand-in inpainter here)."""
    photo = np.full((1000, 800, 3), 200, dtype=np.uint8)
    photo[100:300, 250:550] = (40, 30, 25)  # dark hair
    labels = np.zeros((1000, 800), dtype=np.uint8)
    labels[100:300, 250:550] = pb.HAIR
    labels[300:600, 280:520] = 1  # face below it
    seen = {}

    def wall(rgb, mask):
        seen["shape"] = rgb.shape
        out = rgb.copy()
        out[mask > 0] = (200, 200, 200)
        return out

    old = pb.old_hair(labels)
    assert old[200, 400] and not old[450, 400]  # the hair, never the face
    plate = pb.rebuild(photo, old, inpaint=wall, max_side=256)
    assert max(seen["shape"][:2]) <= 256 and seen["shape"][0] % 8 == 0 and seen["shape"][1] % 8 == 0
    assert (plate[200, 400] == 200).all()  # the hair area rebuilt as wall
    assert (plate[~old] == photo[~old]).all()  # nothing outside it touched
    assert (pb.rebuild(photo, np.zeros_like(old)) == photo).all()
