"""2 Dec 2026, the user's black kameez: the store model's clasped hands touched the gap between arm and
body, so the hole they left in the cut-out garment was not "enclosed", stayed white, and the try-on drew
two white blobs on the user (with their hoodie showing through). Hands held in front of the garment are
rebuilt as fabric; hands hanging at the sides are not."""

import numpy as np
from PIL import Image

from services.tryon import garment_prep as gp
from services.tryon.person_keep import FACE, LEFT_ARM, RIGHT_ARM, UPPER


def _model_photo():
    parse = np.zeros((512, 384), np.uint8)
    parse[40:110, 160:220] = FACE
    parse[110:470, 110:270] = UPPER  # the kameez
    parse[110:300, 80:110] = UPPER  # a long sleeve
    parse[280:330, 110:200] = LEFT_ARM  # clasped hands over the kameez ...
    parse[300:330, 100:110] = LEFT_ARM  # ... reaching the gap beside the sleeve: an OPEN hole
    parse[300:360, 290:320] = RIGHT_ARM  # a hand hanging at the side, outside the kameez
    photo = np.full((512, 384, 3), 235, np.uint8)
    photo[parse == UPPER] = (25, 28, 30)
    photo[np.isin(parse, (LEFT_ARM, RIGHT_ARM))] = (200, 160, 140)
    photo[parse == FACE] = (210, 170, 150)
    return Image.fromarray(photo), parse


def test_hands_in_front_of_the_garment_are_found_but_not_hands_at_the_side():
    photo, parse = _model_photo()
    garment = parse == UPPER
    front = gp.hands_in_front(parse, photo.size, garment)
    assert front is not None
    assert front[300, 150]  # the clasped hands, though their hole is open at one side
    assert not front[330, 305]  # the hand hanging beside the body


def test_the_clasped_hands_are_rebuilt_as_fabric():
    photo, parse = _model_photo()

    def fake_lama(rgb, mask):
        out = rgb.copy()
        out[mask] = (25, 28, 30)  # "the fabric around it"
        return out

    garment = parse == UPPER
    front = gp.hands_in_front(parse, photo.size, garment)
    whole, filled = gp._fill_hand_holes(np.asarray(photo), garment, extra=front, inpaint=fake_lama)
    assert filled is not None and whole[300, 150]
    assert tuple(filled[300, 150]) == (25, 28, 30)  # fabric, not a white or skin-coloured hole
    assert tuple(filled[330, 305]) == (200, 160, 140)  # the side hand is untouched (it is cut away later)


def test_the_whole_cut_out_has_no_hole_where_the_hands_were():
    photo, parse = _model_photo()
    matte = (parse > 0).astype(np.float32)

    def fake_lama(rgb, mask):
        out = rgb.copy()
        out[mask] = (25, 28, 30)
        return out

    cut = gp.extract(photo, parse, "dresses", size=(384, 512), matte=matte, inpaint=fake_lama)
    a = np.asarray(cut).astype(int)
    # the kameez area where the hands were: dark fabric, no white or skin-coloured patch
    ys, xs = np.nonzero((a.sum(axis=2) < 200))
    box = a[ys.min():ys.max(), xs.min():xs.max()]
    middle = box[box.shape[0] // 2 - 20: box.shape[0] // 2 + 20, box.shape[1] // 3: 2 * box.shape[1] // 3]
    assert middle.max() < 120
