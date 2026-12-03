"""24 Nov 2026: a kameez with a gharara on bare legs came out as the kameez with its pleats as a fringe,
and a cropped tee on a woman in a long coat left a half see-through pink patch below it."""

import numpy as np
import pytest
from PIL import Image

from services.tryon import main as tryon
from services.tryon import person_keep as pk
from shared.schemas.errors import AppError


def _kp(ankles=True):
    kp = np.zeros((18, 2))
    kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (130, 110), (254, 110)
    kp[pk.R_HIP], kp[pk.L_HIP] = (160, 250), (224, 250)
    kp[9], kp[12] = (165, 360), (220, 360)  # knees
    if ankles:
        kp[pk.R_ANKLE], kp[pk.L_ANKLE] = (165, 470), (220, 470)
    return kp


class TestOutfitWithTrousers:
    @pytest.mark.parametrize("name", ["Embroidered Kameez with Gharara", "3 Piece Lawn Suit", "khaddar suit",
                                      "silk shirt and shalwar", "printed pc lawn", "Maxi dress"])
    def test_named_bottoms(self, name):
        assert pk.has_bottom(name)

    def test_a_plain_dress_has_none(self):
        assert not pk.has_bottom("floral midi dress") and not pk.has_bottom("")

    def test_from_the_product_photo(self):
        parse = np.zeros((512, 384), np.uint8)
        parse[100:260, 120:264] = pk.DRESS
        parse[260:480, 130:254] = pk.PANTS  # trousers to the ankles, no bare leg
        assert pk.has_bottom("", parse)
        knee = parse.copy()
        knee[260:330, 130:254] = pk.SKIRT
        knee[330:480] = 0
        knee[330:480, 150:180] = pk.LEFT_LEG  # a knee-length skirt and bare calves
        knee[330:480, 205:235] = pk.RIGHT_LEG
        assert not pk.has_bottom("", knee)

    def test_bare_legs_down_to_the_ankles_may_be_painted_but_never_the_feet(self):
        parse = np.zeros((512, 384), np.uint8)
        parse[100:300, 120:264] = pk.DRESS  # a short dress
        parse[300:470, 150:180] = pk.LEFT_LEG  # bare legs
        parse[300:470, 205:235] = pk.RIGHT_LEG
        parse[470:500, 150:180] = pk.LEFT_LEG  # bare feet
        parse[490:505, 150:180] = 9  # a sandal
        kp = _kp()
        legs = pk.leg_area(parse, kp)
        assert legs[400, 165] and legs[400, 220]  # both legs
        assert legs[400, 192]  # the gap between them: a shalwar fills it
        assert legs[400, 145]  # and room beside them for a wide gharara
        assert not legs[200, 192]  # above the hips: the kameez's own mask
        mask = np.zeros_like(legs)
        mask[100:300, 120:264] = True
        keep = pk.keep_mask(parse, kp)
        paint = pk.paint_mask(mask | legs, parse, "dresses", keep)
        assert paint[400, 165] and not paint[495, 165]  # the legs, never the feet

    def test_without_hips_nothing(self):
        assert not pk.leg_area(np.ones((512, 384), np.uint8), np.zeros((18, 2))).any()


def test_a_short_top_over_a_long_coat_keeps_the_coat_below_it_when_no_trousers_show():
    h, w = 512, 384
    orig = np.zeros((h, w), np.uint8)
    orig[40:90, 160:224] = pk.FACE
    orig[100:512, 100:284] = pk.UPPER  # a long coat down past the bottom of the photo
    work = np.full((h, w, 3), 120, np.uint8)
    work[40:90, 160:224] = (200, 150, 120)
    work[100:512, 100:284] = (215, 205, 190)  # beige coat
    out = work.copy()
    out[100:330, 110:274] = (120, 20, 30)  # a maroon cropped tee
    out[330:512, 110:274] = (235, 170, 160)  # the model's invented pink skin and skirt below it
    gen = orig.copy()
    gen[100:512] = 0
    gen[100:330, 110:274] = pk.UPPER
    gen[330:420, 110:274] = pk.LEFT_LEG
    gen[420:512, 110:274] = pk.SKIRT
    paint = np.zeros((h, w), bool)
    paint[95:512, 95:290] = True
    garment = Image.new("RGB", (192, 256), "white")
    garment.paste((120, 20, 30), (30, 20, 160, 150))
    fixed, n = pk.fix_generated(Image.fromarray(out), Image.fromarray(work), gen, orig, paint, "upper_body", garment)
    f = np.asarray(fixed).astype(int)
    assert n > 0
    assert np.abs(f[450, 190] - (215, 205, 190)).sum() < 20  # the person's own coat below the new top
    assert np.abs(f[200, 190] - (120, 20, 30)).sum() < 10  # the new top untouched


def test_with_the_persons_own_trousers_in_the_photo_the_coat_does_not_come_back():
    h, w = 512, 384
    orig = np.zeros((h, w), np.uint8)
    orig[40:90, 160:224] = pk.FACE
    orig[100:380, 100:284] = pk.UPPER  # a long top ...
    orig[380:500, 140:244] = pk.PANTS  # ... over trousers that show below it
    work = np.full((h, w, 3), 120, np.uint8)
    work[100:380, 100:284] = (215, 205, 190)
    work[380:500, 140:244] = (40, 50, 90)
    out = work.copy()
    out[100:300, 110:274] = (120, 20, 30)  # a tee
    out[300:380, 140:244] = (90, 90, 90)  # trousers drawn where the long top was
    gen = orig.copy()
    gen[100:380] = 0
    gen[100:300, 110:274] = pk.UPPER
    gen[300:380, 140:244] = pk.PANTS
    paint = np.zeros((h, w), bool)
    paint[95:385, 95:290] = True
    fixed, _ = pk.fix_generated(Image.fromarray(out), Image.fromarray(work), gen, orig, paint, "upper_body")
    f = np.asarray(fixed).astype(int)
    assert np.abs(f[340, 190] - (215, 205, 190)).sum() > 60  # not the old top: the drawn trousers, recoloured
    assert np.abs(f[340, 190] - (40, 50, 90)).sum() < 40


def _person(sleeves=True):
    """A person in a long-sleeved top (or bare arms), arms by the sides, and DensePose's body."""
    parse = np.zeros((512, 384), np.uint8)
    parse[40:100, 160:224] = pk.FACE
    parse[110:300, 120:264] = pk.UPPER
    arm = pk.UPPER if sleeves else pk.LEFT_ARM
    parse[120:300, 95:120] = arm
    parse[120:300, 264:289] = arm if sleeves else pk.RIGHT_ARM
    parse[300:500, 130:254] = pk.PANTS
    body = np.zeros_like(parse, bool)
    body[40:500, 125:259] = True  # head, torso, legs
    body[120:300, 98:125] = body[120:300, 259:286] = True  # the real arms (under the sleeves)
    kp = np.zeros((18, 2))
    kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (120, 118), (264, 118)
    kp[pk.R_WRIST], kp[pk.L_WRIST] = (105, 300), (279, 300)
    kp[pk.R_HIP], kp[pk.L_HIP] = (160, 300), (224, 300)
    return parse, body, kp


class TestDrawnBodyParts:
    def test_an_arm_drawn_longer_and_wider_than_the_persons_own_is_found(self):
        orig, body, _ = _person()
        gen = orig.copy()
        gen[120:300, 95:120] = pk.LEFT_ARM  # the bare arm the tee needs: where the real arm is
        gen[120:360, 40:95] = pk.LEFT_ARM  # ... and a fat, long arm out into the background
        paint = np.zeros_like(orig, bool)
        paint[100:380, 30:300] = True
        fake = pk.invented_limbs(gen, orig, paint, body)
        assert fake[340, 60] and fake[200, 50]  # the invented part
        assert not fake[200, 110]  # the real arm stays
        assert not pk.invented_limbs(gen, orig, paint, None).any()  # no body map: nothing judged

    def test_the_notes_say_what_the_ai_had_to_draw_and_why(self):
        orig, body, kp = _person()
        gen = orig.copy()
        gen[120:300, 95:120] = pk.LEFT_ARM  # bare arms drawn where sleeves were
        gen[120:300, 264:289] = pk.RIGHT_ARM
        paint = np.zeros_like(orig, bool)
        paint[105:305, 90:295] = True
        notes = pk.accuracy_notes(orig, gen, paint, kp, body, "upper_body")
        assert "arms_drawn" in notes and "hands_in_front" not in notes and "loose_clothes" not in notes
        kp2 = kp.copy()
        kp2[pk.R_WRIST] = (190, 250)  # a hand in front of the stomach
        assert "hands_in_front" in pk.accuracy_notes(orig, gen, paint, kp2, body, "upper_body")
        coat = orig.copy()
        coat[110:300, 40:344] = pk.UPPER  # a coat far wider than the body under it
        assert "loose_clothes" in pk.accuracy_notes(coat, gen, paint, kp, body, "upper_body")
        no_hips = kp.copy()
        no_hips[pk.R_HIP] = no_hips[pk.L_HIP] = 0
        assert "cut_at_hips" in pk.accuracy_notes(orig, gen, paint, no_hips, body, "upper_body")

    def test_nothing_to_say_for_a_plain_swap(self):
        orig, body, kp = _person(sleeves=False)
        paint = np.zeros_like(orig, bool)
        paint[105:305, 115:270] = True
        assert pk.accuracy_notes(orig, orig, paint, kp, body, "upper_body") == []


def test_the_notes_travel_inside_the_result_jpeg():
    import io

    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(buf, "JPEG")
    jpeg = buf.getvalue()
    tagged = tryon.with_notes(jpeg, ["arms_drawn", "layered"])
    assert tryon.notes_in(tagged[:2048]) == ["arms_drawn", "layered"]
    assert tagged[2:4] == b"\xff\xe0"  # JFIF's header still first
    assert Image.open(io.BytesIO(tagged)).size == (64, 64)  # still a valid picture
    assert tryon.with_notes(jpeg, []) == jpeg and tryon.notes_in(jpeg) == []


def test_each_note_once_naming_the_photos_when_only_some():
    views = [tryon._View(angle="front", cache_key="a", status="done", notes=["arms_drawn", "hair_over"]),
             tryon._View(angle="left", cache_key="b", status="done", notes=["arms_drawn", "unknown_code"])]
    notes = tryon._accuracy_notes(views)
    assert notes[0] == tryon.ACCURACY_NOTES["arms_drawn"]  # both photos: no names
    assert notes[1] == tryon.ACCURACY_NOTES["hair_over"] + " (front photo)"
    assert len(notes) == 2


def _garment(category="dress", cover_legs=True):
    return tryon._Garment(item_id="x", category=category, jpeg=b"", ref="r", caption="c", cover_legs=cover_legs)


def _check(*names):
    return {"keypoints": [{"name": n, "x": 0.5, "y": 0.5, "confidence": 0.9} for n in ("nose", *names)]}


class TestLegsInThePhoto:
    def test_a_full_outfit_on_a_photo_ending_above_the_knees_is_refused_with_the_reason(self):
        with pytest.raises(AppError) as err:
            tryon._check_legs(_garment(), {"front": _check("left_hip", "right_hip")})
        assert err.value.code == "BODY_CUT_OFF"
        assert "shalwar or trousers" in err.value.message and "head to feet" in err.value.message

    def test_checked_as_a_full_outfit_already_the_photo_check_decided(self):
        assert tryon._check_legs(_garment(), {"front": _check("left_hip")}, "dress") is None

    def test_knees_but_no_ankles_is_tried_on_with_a_note(self):
        note = tryon._check_legs(_garment(), {"front": _check("left_knee", "right_knee")})
        assert note.startswith("Your photo ends above the ankles")

    def test_the_whole_body_needs_no_note(self):
        assert tryon._check_legs(_garment(), {"front": _check("left_knee", "left_ankle")}) is None

    def test_a_top_is_never_checked_and_an_unseen_body_is_left_to_the_gpu(self):
        assert tryon._check_legs(_garment("upper"), {"front": _check()}) is None
        assert tryon._check_legs(_garment(), {"front": {"keypoints": []}}) is None

    def test_names_the_side_photo(self):
        checks = {"front": _check("left_ankle"), "left": _check("left_knee")}
        assert tryon._check_legs(_garment(), checks).startswith("Your left photo ends")
