"""23 Nov 2026: loose scraps beside the wrists, a straight-edged block of bare wall and specks of the
old t-shirt where the close-up pass drew nothing, a torn outfit cut from a dark runway photo."""

import numpy as np
from PIL import Image

from services.tryon import garment_prep as gp
from services.tryon import person_keep as pk


def test_loose_scraps_go_and_the_garment_with_both_sleeves_stays():
    a = np.zeros((400, 300), np.float32)
    a[50:350, 80:220] = 1  # the garment
    a[60:300, 40:70] = 1  # a sleeve, joined below
    a[300:310, 40:80] = 1
    a[200:212, 5:17] = 1  # a loose scrap beside the wrist
    out = pk.drop_islands(a)
    assert out[200, 150] > 0.99 and out[150, 55] > 0.99  # garment and sleeve
    assert out[206, 10] < 0.01  # the scrap


def test_where_the_close_up_draws_nothing_over_the_person_the_first_pass_comes_back():
    size, box = (100, 100), (0, 0, 100, 100)
    pass1 = Image.new("RGB", size, (20, 60, 20))  # the first pass's green kurta
    canvas2 = Image.new("RGB", size, (230, 230, 230))  # its top taken back to the wall
    alpha2 = np.zeros((100, 100), np.uint8)
    alpha2[:, :50] = 255  # the close-up drew only the left half ...
    gen = Image.new("RGB", size, (10, 90, 10))
    pass2 = Image.composite(gen, canvas2, Image.fromarray(alpha2))
    matte2 = np.ones((100, 100), np.float32)
    matte2[:, 90:] = 0  # ... and the last 10 columns are background
    out = np.asarray(pk.merge_detail(pass1, pass2, canvas2, Image.fromarray(alpha2), box, matte2)).astype(int)
    assert tuple(out[50, 20]) == (10, 90, 10)  # the close-up where it drew
    assert tuple(out[50, 70]) == (20, 60, 20)  # the first pass over the person, never the wall
    assert tuple(out[50, 95]) == (230, 230, 230)  # the wall where there is no person


def test_a_full_outfit_comes_from_the_cut_out_and_a_hand_hole_is_rebuilt():
    img = np.full((512, 384, 3), 30, np.uint8)  # a dark runway
    parse = np.zeros((512, 384), np.uint8)
    parse[30:80, 160:224] = pk.FACE
    img[80:470, 120:264] = (20, 70, 30)  # green kurta and trousers
    parse[80:300, 120:264] = pk.UPPER
    parse[330:470, 150:180] = pk.PANTS  # the parsing lost one trouser leg and the kurta's hem
    parse[180:210, 170:200] = pk.LEFT_ARM  # a hand over the kurta
    img[180:210, 170:200] = (200, 150, 120)
    matte = np.zeros((512, 384), np.float32)
    matte[30:470, 120:264] = 1  # the cut-out: the whole model
    out = np.asarray(gp.extract(Image.fromarray(img), parse, "dresses", matte=matte)).astype(int)
    green = (np.abs(out - (20, 70, 30)).sum(axis=2) < 40)
    skin = (np.abs(out - (200, 150, 120)).sum(axis=2) < 40)
    rows = np.flatnonzero(green.any(axis=1))
    width = lambda f: green[int(rows[0] + f * (len(rows) - 1))].sum()  # noqa: E731
    assert width(0.9) > 0.8 * width(0.3)  # the trousers as wide as the kurta: both legs, not the parsed one
    assert skin.sum() == 0  # the hand is rebuilt as fabric, not kept, and no white hole


def test_a_long_eastern_top_paints_down_to_the_knees_but_a_tee_stops_at_the_hips():
    """23 Nov 2026: a woman's own long kameez (its lower half parsed as a skirt) stayed below a new
    lawn shirt; a kameez or kurti is worn long, so its try-on may paint down to the knees."""
    parse = np.zeros((512, 384), np.uint8)
    parse[40:90, 160:224] = pk.FACE
    parse[100:250, 120:264] = pk.UPPER
    parse[250:420, 130:254] = pk.SKIRT  # the old kameez's lower half
    parse[420:500, 150:240] = pk.PANTS
    kp = np.zeros((18, 2))
    kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (130, 110), (254, 110)
    kp[pk.R_HIP], kp[pk.L_HIP] = (160, 250), (224, 250)
    kp[9], kp[12] = (165, 380), (220, 380)  # knees
    mask = np.zeros_like(parse, bool)
    mask[100:250, 120:264] = True
    none = np.zeros_like(mask)
    assert pk.long_top("piece lawn embroidered shirt", "upper_body") and not pk.long_top("graphic tee", "upper_body")
    long = pk.paint_mask(mask, parse, "upper_body", none, down_to=pk.knee_row(kp, parse.shape))
    short = pk.paint_mask(mask, parse, "upper_body", none)
    assert long[350, 190] and not long[460, 190]  # the old kameez to the knee; the trousers below it stay
    assert not short[350, 190]  # a tee: the skirt stays


def test_the_old_top_showing_between_long_hair_is_repainted_but_hair_stays():
    """23 Nov 2026: blue patches of an old t-shirt stayed at the collar, kept as hair."""
    img = np.full((512, 384, 3), 200, np.uint8)
    parse = np.zeros((512, 384), np.uint8)
    parse[20:100, 140:244] = pk.HAIR
    img[20:100, 140:244] = (35, 30, 28)  # black hair on the head
    parse[100:300, 100:284] = pk.UPPER
    img[100:300, 100:284] = (30, 60, 200)  # a blue t-shirt
    parse[95:160, 110:140] = pk.HAIR  # long hair over the shoulder ...
    img[95:160, 110:125] = (35, 30, 28)  # ... strands
    img[95:160, 125:140] = (40, 55, 150)  # ... and the blue shirt between them
    new = pk.hair_spill(parse, Image.fromarray(img))
    assert new[130, 132] == pk.UPPER  # the shirt between the strands: repainted
    assert new[130, 115] == pk.HAIR and new[50, 190] == pk.HAIR  # the strands and the head: kept
    dark = img.copy()
    dark[100:300, 100:284] = (30, 30, 32)  # black hair on a black top: nothing can be told apart
    assert (pk.hair_spill(parse, Image.fromarray(dark)) == parse).all()


def test_the_drawing_is_corrected_where_the_model_went_wrong():
    """23 Nov 2026 (28-photo evaluation): invented hair on a shoulder, bare legs drawn over the person's
    trousers, an olive blob on a beige suit, an invented bare midriff over the person's own top."""
    h, w = 512, 384
    orig = np.zeros((h, w), np.uint8)
    orig[40:90, 160:224] = pk.FACE
    orig[100:300, 110:274] = pk.UPPER
    orig[300:480, 140:244] = pk.PANTS
    work = np.full((h, w, 3), 210, np.uint8)
    work[40:90, 160:224] = (200, 150, 120)  # the person's skin
    work[100:300, 110:274] = (230, 230, 230)  # a white top
    work[300:480, 140:244] = (40, 50, 90)  # navy trousers
    garment = Image.new("RGB", (192, 256), "white")
    garment.paste((150, 130, 100), (30, 20, 160, 230))  # a beige kurta
    out = work.copy()
    out[100:300, 110:274] = (150, 130, 100)  # the kurta, drawn
    out[150:170, 180:200] = (140, 150, 40)  # an olive blob
    out[300:340, 140:244] = (235, 235, 235)  # white "legs" over the trousers
    gen = orig.copy()
    gen[300:340, 140:244] = pk.LEFT_LEG
    paint = np.zeros((h, w), bool)
    paint[95:345, 105:280] = True
    fixed, n = pk.fix_generated(Image.fromarray(out), Image.fromarray(work), gen, orig, paint, "upper_body", garment)
    f = np.asarray(fixed).astype(int)
    assert n > 0
    assert np.abs(f[320, 190] - (40, 50, 90)).sum() < 30  # the person's own trousers came back
    assert np.abs(f[160, 190] - (150, 130, 100)).sum() < 60  # the blob is rebuilt as the kurta's beige
    assert np.abs(f[250, 130] - (150, 130, 100)).sum() < 10  # the kurta itself untouched
    # a beige garment is never mistaken for bare skin
    _, n2 = pk.fix_generated(Image.fromarray(work), Image.fromarray(work), orig, orig, paint, "upper_body", garment)
    assert n2 == 0


def test_feet_are_kept():
    parse = np.zeros((512, 384), np.uint8)
    parse[300:470, 140:244] = pk.PANTS
    parse[470:500, 140:180] = pk.LEFT_LEG  # bare feet
    parse[490:505, 140:180] = 9  # a sandal
    kp = np.zeros((18, 2))
    kp[10], kp[13] = (160, 465), (220, 465)
    keep = pk.keep_mask(parse, kp)
    assert keep[480, 160] and keep[495, 160] and not keep[400, 190]
