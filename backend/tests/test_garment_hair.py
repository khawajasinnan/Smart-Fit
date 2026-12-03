"""25 Nov 2026: a store model's long hair lying over the garment is rebuilt as fabric (LaMa), so the
try-on is never shown a white notch or a hair blotch on the kameez; nothing above her chin is garment."""

import numpy as np
from PIL import Image

from services.tryon import garment_prep as gp
from services.tryon.person_keep import FACE, HAIR, UPPER


def _model_photo():
    parse = np.zeros((512, 384), np.uint8)
    parse[40:120, 150:230] = FACE
    parse[30:60, 140:240] = HAIR
    parse[120:420, 110:270] = UPPER
    parse[100:300, 120:150] = HAIR  # long hair hanging down over the kameez
    photo = np.full((512, 384, 3), 235, np.uint8)
    photo[parse == UPPER] = (150, 120, 90)
    photo[parse == HAIR] = (20, 15, 15)
    photo[parse == FACE] = (210, 170, 150)
    return Image.fromarray(photo), parse


def test_hair_below_the_chin_over_the_garment_is_found():
    photo, parse = _model_photo()
    garment = parse == UPPER
    over = gp.hair_over_garment(parse, photo.size, garment)
    assert over is not None and over[200, 135] and not over[45, 190]  # the hanging lock, not the head's hair


def test_the_lock_is_rebuilt_as_fabric_and_lama_never_sees_the_hair():
    photo, parse = _model_photo()
    seen = {}

    def fake_lama(rgb, mask):
        seen["hair_hidden"] = bool(mask[np.all(rgb < 40, axis=-1)].all())  # every dark hair pixel is masked
        out = rgb.copy()
        out[mask] = (150, 120, 90)  # "the fabric around it"
        return out

    garment = parse == UPPER
    over = gp.hair_over_garment(parse, photo.size, garment)
    hide = parse == HAIR
    whole, filled = gp._fill_hand_holes(np.asarray(photo), garment, extra=over, inpaint=fake_lama, hide=hide)
    assert filled is not None and whole[200, 135]
    assert tuple(filled[200, 135]) == (150, 120, 90)  # fabric where the hair lay
    assert seen["hair_hidden"]
