"""2 Dec 2026: a drawing of the whole picture (Qwen-Image-Edit) becomes the preview as: the drawn head,
the user's REAL eyes / brows / nose / mouth on it, the photo's own background and clothes."""

import numpy as np

from services.hairstyle import paste_back as pb


def _scene():
    h, w = 400, 300
    photo = np.full((h, w, 3), (90, 160, 90), np.uint8)  # a green wall
    labels = np.zeros((h, w), np.uint8)
    labels[40:120, 70:230] = pb.HAIR  # the user's old long hair ...
    labels[120:330, 70:100] = pb.HAIR  # ... hanging past the face
    labels[100:280, 100:200] = pb.SKIN
    labels[160:175, 120:140] = 4  # an eye
    labels[220:235, 130:170] = 11  # the mouth
    labels[330:, :] = pb.CLOTH
    photo[labels == pb.HAIR] = (30, 20, 15)
    photo[labels == pb.SKIN] = (200, 160, 140)
    photo[np.isin(labels, (4, 11))] = (10, 10, 200)  # the user's real features: blue
    photo[labels == pb.CLOTH] = (200, 120, 0)
    fill = np.full((h, w, 3), (128, 128, 128), np.uint8)  # the drawing's own (grey) background
    flabels = np.zeros((h, w), np.uint8)
    flabels[50:110, 90:210] = pb.HAIR  # a short style
    flabels[95:290, 95:205] = pb.SKIN
    flabels[160:175, 122:142] = 4
    flabels[330:, :] = pb.CLOTH
    fill[flabels == pb.HAIR] = (150, 100, 50)
    fill[flabels == pb.SKIN] = (205, 165, 145)
    fill[flabels == 4] = (0, 200, 0)  # the drawing's own eye: green
    fill[flabels == pb.CLOTH] = (0, 0, 0)
    plate = photo.copy()
    plate[labels == pb.HAIR] = (90, 160, 90)  # old hair rebuilt as the wall
    return photo, labels, fill, flabels, plate


def test_the_drawn_hair_the_real_features_and_the_photos_own_background():
    photo, labels, fill, flabels, plate = _scene()
    out = pb.compose_drawn(photo, fill, flabels, labels, plate).astype(int)
    # the new hair, in the user's own colour (dark), not the drawing's brown (2 Dec 2026)
    assert out[70, 150].max() < 100 and abs(out[70, 150] - (150, 100, 50)).max() > 40
    assert abs(out[250, 110] - (200, 160, 140)).max() < 25  # the REAL cheek (the face's own shape)
    assert out[167, 130, 2] > 150 and out[167, 130, 1] < 120  # the REAL eye (blue), not the drawn green one
    assert abs(out[20, 20] - (90, 160, 90)).max() < 10  # the photo's own wall, never the drawing's grey
    assert abs(out[380, 150] - (200, 120, 0)).max() < 10  # the photo's own clothes
    assert abs(out[300, 80] - (90, 160, 90)).max() < 25  # the old long hair: gone (rebuilt wall)


def test_compose_uses_it_when_a_drawing_is_given():
    photo, labels, fill, flabels, plate = _scene()
    quad = np.array([[60, 40], [60, 300], [240, 300], [240, 40]], np.float64)
    aligned = np.zeros((1024, 1024, 3), np.uint8)
    gen = np.zeros((1024, 1024), np.uint8)
    out = pb.compose(photo, aligned, quad, gen, np.zeros((1024, 1024), bool), labels, plate=plate,
                     fill=fill, fill_labels=flabels)
    assert np.array_equal(out, pb.compose_drawn(photo, fill, flabels, labels, plate))


def test_a_stray_face_part_in_the_hair_does_not_stretch_the_real_face():
    """2 Dec 2026: a curl on the crown parsed as a brow pulled the user's old hair back over the new style."""
    photo, labels, fill, flabels, plate = _scene()
    labels[50:56, 140:150] = 6  # a "brow" in the old hair on the crown
    parts = pb.face_parts(labels)
    assert not parts[50:56, 140:150].any() and parts[160:175, 120:140].all()
    out = pb.compose_drawn(photo, fill, flabels, labels, plate).astype(int)
    assert not (abs(out[52, 145] - (10, 10, 200)).max() < 10)  # the stray "brow" isn't pasted back


def test_stray_hair_in_the_background_is_not_rebuilt():
    """2 Dec 2026: bark parsed as hair, far from the head, came out as a grey patch in the trees."""
    _, labels, *_ = _scene()
    labels[5:15, 250:260] = pb.HAIR  # a small bit far from the head
    hair = pb.head_hair(labels)
    assert not hair[5:15, 250:260].any() and hair[60, 150]


def test_a_small_hole_in_the_drawn_hair_is_filled_a_big_gap_is_not():
    mask = np.zeros((100, 100), bool)
    mask[10:90, 10:90] = True
    mask[30:33, 30:33] = False  # a shine parsed as "not hair"
    mask[50:80, 50:80] = False  # a real gap
    out = pb.fill_holes(mask)
    assert out[31, 31] and not out[60, 60]


def test_bangs_over_the_brows_stay_over_the_real_face():
    """3 Dec 2026: curtain bangs were cut off where the real brows were cloned back on top of them."""
    photo, labels, fill, flabels, plate = _scene()
    labels[150:156, 115:185] = 6  # the user's real brows
    photo[labels == 6] = (10, 10, 200)
    flabels[95:158, 110:190] = pb.HAIR  # the new style's bangs come down over the brows
    fill[flabels == pb.HAIR] = (150, 100, 50)
    out = pb.compose_drawn(photo, fill, flabels, labels, plate).astype(int)
    assert out[153, 150, 2] < 150  # the bangs (dark, the user's colour), not the blue brow cloned over them
    assert out[167, 130, 2] > 150  # the real eye below them is still the photo's
