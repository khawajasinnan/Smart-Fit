"""25 Nov 2026, "don't make the outfit blur": the garment's 2x finish is sharper, and a full outfit
whose first pass was zoomed gets the close-up pass of its top too."""

import numpy as np
from PIL import Image, ImageFilter

from services.tryon import person_keep as pk


def _texture(w=96, h=128, seed=0):
    rng = np.random.default_rng(seed)
    small = (rng.random((h // 8, w // 8, 3)) * 255).astype(np.uint8)
    return Image.fromarray(small).resize((w, h), Image.BICUBIC)


def _sharpness(img):
    a = np.asarray(img.convert("L"), dtype=float)
    return (a[1:-1, 1:-1] * 4 - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]).var()


def test_the_new_finish_is_sharper_than_the_old_one():
    esr = _texture(seed=1)
    soft = esr.filter(ImageFilter.GaussianBlur(2))
    old = pk.finish_upscale(soft, esr, share=pk.OLD_SHARP_SHARE, unsharp=None)
    new = pk.finish_upscale(soft, esr)
    assert new.size == esr.size and new.mode == "RGB"
    assert _sharpness(new) > _sharpness(old) * 1.2


def test_a_saved_mix_gives_back_the_upscalers_picture():
    esr, soft = _texture(seed=2), _texture(seed=3)
    mixed = Image.blend(soft, esr, pk.OLD_SHARP_SHARE)
    back = np.asarray(pk.esr_from(mixed, soft), dtype=int)
    assert np.abs(back - np.asarray(esr, dtype=int)).max() <= 2  # rounding only


def test_a_zoomed_first_pass_is_put_in_the_whole_pictures_frame():
    parse = np.full((512, 384), 4, np.uint8)  # the window: all top garment
    keep = np.zeros((512, 384), bool)
    keep[:50] = True  # the face, kept
    alpha = Image.new("L", (600, 800), 255)
    size, box = (1536, 2048), (468, 200, 1068, 1000)  # a 600x800 window in a 1536x2048 picture
    g, k, a = pk.to_whole(parse, keep, alpha, box, size)
    assert g.shape == parse.shape and k.shape == keep.shape and a.size == size
    sx0, sy0, sx1, sy1 = round(468 * 384 / 1536), round(200 * 512 / 2048), round(1068 * 384 / 1536), round(1000 * 512 / 2048)
    assert (g[sy0 + 20:sy1 - 2, sx0 + 2:sx1 - 2] == 4).all() and g[:sy0].max() == 0 and g[:, :sx0].max() == 0
    assert k[:sy0].all() and k[:, :sx0].all()  # outside the window: never redrawn
    assert k[sy0 + 2, sx0 + 5] and not k[sy1 - 5, sx0 + 5]  # the window's own keep, in place
    aa = np.asarray(a)
    assert aa[600, 700] == 255 and aa[100, 100] == 0 and aa[1500, 700] == 0


def test_the_close_up_runs_only_when_it_draws_the_top_clearly_bigger():
    size = (1536, 2048)
    assert pk.detail_gain(None, (300, 100, 1200, 1000), size) > pk.DETAIL_MIN_GAIN  # 2048 / 900
    assert pk.detail_gain((0, 100, 1536, 1900), (300, 100, 1200, 1000), size) > pk.DETAIL_MIN_GAIN  # 1800 / 900
    assert pk.detail_gain((0, 100, 1536, 1100), (300, 100, 1200, 1000), size) < pk.DETAIL_MIN_GAIN  # 1000 / 900


def test_a_zoomed_suit_gets_its_close_up_window():
    """End to end on the maps: a full-length suit zoomed at 1.15x has its top found in the whole frame."""
    parse = np.zeros((512, 384), np.uint8)
    parse[60:250, 100:284] = pk.TOP_GARMENT[0]  # kameez
    parse[250:480, 120:264] = 6  # shalwar
    keep = np.zeros((512, 384), bool)
    size, box = (1536, 2048), (100, 80, 1436, 1861)
    g, k, a = pk.to_whole(parse, keep, Image.new("L", (1336, 1781), 255), box, size)
    dbox = pk.detail_box(g)
    assert dbox is not None
    assert pk.detail_gain(box, pk.to_pixels(dbox, size), size) >= pk.DETAIL_MIN_GAIN
