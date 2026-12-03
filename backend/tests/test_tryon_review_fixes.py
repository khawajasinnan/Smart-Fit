"""The try-on fixes from the 1 Dec 2026 review ("SmartFit Virtual Try-On: Problems, Fixes and Debugging
Prompt"), each found from a saved run's stages (scripts/tryon_stages.py) and switchable (person_keep.FIXES).

m12: a grey-green striped polo's light stripes were taken for the model's leftover mask grey.
w07: OpenPose picked a man standing behind the user; the mask and drawing followed him.
m10/m05: under a short polo over a long kameez the model drew a pale skirt or a wide block.
"""

import numpy as np
from PIL import Image

from services.tryon import person_keep as pk


def _garment(colours: list[tuple[tuple[int, int, int], float]], size=(192, 256)) -> Image.Image:
    """A product photo on white: horizontal bands of the given colours (colour, share of the height)."""
    w, h = size
    a = np.full((h, w, 3), 255, np.uint8)
    y = int(h * 0.1)
    for colour, share in colours:
        n = int(h * 0.8 * share)
        a[y:y + n, int(w * 0.15):int(w * 0.85)] = colour
        y += n
    return Image.fromarray(a)


class TestSwitches:
    def test_every_checked_fix_is_on_and_can_be_switched_off_per_call(self):
        # bottom_colour waits for a GPU check; own_sleeves gave way to skin_arms (the user's choice, 2 Dec 2026)
        assert all(on for name, on in pk.FIXES.items() if name not in ("bottom_colour", "own_sleeves"))
        for name, on in pk.FIXES.items():
            assert pk.fix_on(name) == on
            assert not pk.fix_on(name, off=(name,))
        assert not pk.fix_on("not_a_fix")


class TestGarmentGreys:
    def _drawing_with_grey_band(self, grey=(127, 128, 127)):
        a = np.full((512, 384, 3), (30, 70, 55), np.uint8)  # dark green stripes
        a[200:260, 100:284] = grey  # a flat grey band across the chest
        return Image.fromarray(a)

    def test_a_grey_the_garment_itself_has_is_not_leftover_grey(self):
        # dark green and a light grey stripe (m12): the model draws the light stripe in shade, mid-grey
        garment = _garment([((30, 70, 55), 0.5), ((166, 168, 165), 0.5)])
        leak = np.zeros((512, 384), bool)
        leak[200:260, 100:284] = True
        kept = pk.drop_garment_greys(leak, self._drawing_with_grey_band(), garment)
        assert not kept.any()

    def test_real_leftover_grey_stays_found(self):
        garment = _garment([((200, 40, 40), 1.0)])  # a red garment: no grey in it
        leak = np.zeros((512, 384), bool)
        leak[200:260, 100:284] = True
        kept = pk.drop_garment_greys(leak, self._drawing_with_grey_band((127, 127, 127)), garment)
        assert kept.sum() == leak.sum()

    def test_grey_leak_applies_it_and_the_switch_turns_it_off(self):
        garment = _garment([((30, 70, 55), 0.5), ((166, 168, 165), 0.5)])
        paint = np.zeros((512, 384), bool)
        paint[150:350, 80:304] = True
        gen = self._drawing_with_grey_band((127, 127, 127))
        on = pk.grey_leak(gen, garment, paint)
        off = pk.grey_leak(gen, garment, paint, off=("leak_garment_colour",))
        assert off[220, 190] and not on[220, 190]


def _two_people(h=512, w=384):
    """The user in the middle, a smaller person standing behind at the right edge."""
    p = np.zeros((h, w), np.uint8)
    p[40:90, 150:210] = pk.FACE
    p[90:330, 110:250] = pk.UPPER
    p[330:500, 130:230] = pk.PANTS
    p[120:300, 320:370] = pk.UPPER  # the other person
    p[100:120, 330:360] = pk.FACE
    return p


class TestMainPerson:
    def test_the_largest_person_is_the_one_dressed(self):
        parse = _two_people()
        mine = pk.main_person(parse)
        assert mine[200, 180] and not mine[200, 350]
        assert pk.others_in_photo(parse, mine)

    def test_one_person_alone_has_no_others(self):
        parse = _two_people()
        parse[:, 300:] = 0
        mine = pk.main_person(parse)
        assert not pk.others_in_photo(parse, mine)
        assert mine[95, 120]  # room around the outline for a longer sleeve or hem

    def test_isolate_blurs_only_the_others(self):
        parse = _two_people()
        mine = pk.main_person(parse)
        img = np.zeros((1024, 768, 3), np.uint8)
        img[::8] = 255  # stripes everywhere: blurred flat where the others are
        out = np.asarray(pk.isolate(Image.fromarray(img), mine)).astype(int)
        assert (out[400, 360] == img[400, 360]).all()  # the user's own pixel (2x of the parse map)
        assert out[400:416, 700].std() < img[400:416, 700].std() / 4  # the other person's area


def _kameez_under_polo(h=512, w=384):
    """orig: a long kameez (UPPER down to row 400) over trousers (rows 400..), the photo's
    trousers 70 px wide; gen: a polo to row 300 and a wide pale 'skirt' below it."""
    orig = np.zeros((h, w), np.uint8)
    orig[40:90, 160:220] = pk.FACE
    orig[90:400, 120:260] = pk.UPPER
    orig[400:500, 155:225] = pk.PANTS
    gen = orig.copy()
    gen[90:400] = 0
    gen[40:90, 160:220] = pk.FACE
    gen[90:300, 120:260] = pk.UPPER
    gen[300:400, 100:280] = pk.SKIRT
    paint = np.zeros((h, w), bool)
    paint[90:410, 95:285] = True
    kp = np.zeros((18, 2))
    kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (130, 100), (250, 100)
    kp[pk.R_HIP], kp[pk.L_HIP] = (165, 290), (215, 290)
    return gen, orig, paint, kp


class TestTrousersBelowTop:
    def test_the_skirt_becomes_trousers_as_wide_as_the_persons_own(self):
        gen, orig, paint, kp = _kameez_under_polo()
        inside, outside = pk.trouser_band(gen, orig, paint, kp)
        assert inside[350, 190] and not inside[350, 110]  # the middle is trousers ...
        assert outside[350, 105] and outside[350, 275]  # ... the skirt's sides are background
        widths = inside.sum(axis=1)[310:400]
        assert widths.max() <= 70 * pk.TROUSER_ROOM + 3

    def test_nothing_when_the_trousers_are_not_in_the_photo(self):
        gen, orig, paint, kp = _kameez_under_polo()
        orig[400:] = 0
        inside, outside = pk.trouser_band(gen, orig, paint, kp)
        assert not inside.any() and not outside.any()

    def test_fix_generated_gives_the_skirt_the_trousers_colour_unless_switched_off(self):
        gen, orig, paint, kp = _kameez_under_polo()
        work = np.full((1024, 768, 3), 200, np.uint8)
        work[800:1000, 310:450] = (70, 55, 40)  # brown trousers in the photo
        out = work.copy()
        out[600:800, 200:560] = (220, 200, 205)  # the pale skirt
        args = (Image.fromarray(out), Image.fromarray(work), gen, orig, paint, "upper_body")
        fixed, _ = pk.fix_generated(*args, keypoints=kp)
        brownish = np.asarray(fixed)[700, 380]
        assert brownish.mean() < 120  # the trousers' colour, not the pale skirt
        untouched, _ = pk.fix_generated(*args, keypoints=kp, off=("trousers_below_top",))
        assert np.asarray(untouched)[700, 380].mean() > 180

    def test_a_long_kurti_is_never_turned_into_trousers(self):
        gen, orig, paint, kp = _kameez_under_polo()
        work = np.full((1024, 768, 3), 200, np.uint8)
        work[800:1000, 310:450] = (70, 55, 40)
        out = work.copy()
        out[600:800, 200:560] = (220, 200, 205)  # here: the kurti's own lower half, parsed as a skirt
        fixed, _ = pk.fix_generated(Image.fromarray(out), Image.fromarray(work), gen, orig, paint, "upper_body",
                                    keypoints=kp, long_garment=True)
        assert np.asarray(fixed)[700, 380].mean() > 180


class TestOwnSleeves:
    def _case(self, arm_share_rows=(150, 330)):
        """A person in long sleeves (parsed as the top) and a drawing with bare arms there."""
        orig = np.zeros((512, 384), np.uint8)
        orig[40:90, 160:220] = pk.FACE
        orig[90:300, 120:260] = pk.UPPER
        orig[100:330, 85:120] = pk.UPPER  # the sleeves
        orig[100:330, 260:295] = pk.UPPER
        gen = orig.copy()
        gen[100:150, 85:120] = pk.UPPER  # short new sleeves ...
        gen[100:150, 260:295] = pk.UPPER
        y0, y1 = arm_share_rows
        gen[y0:y1, 85:120] = pk.LEFT_ARM  # ... and bare arms drawn below them
        gen[y0:y1, 260:295] = pk.RIGHT_ARM
        paint = np.zeros((512, 384), bool)
        paint[90:340, 80:300] = True
        work = np.full((1024, 768, 3), 200, np.uint8)
        work[200:660, 170:240] = (20, 20, 25)  # her black sleeve in the photo
        out = work.copy()
        out[300:660, 170:240] = (205, 160, 130)  # the drawn bare arm
        return Image.fromarray(out), Image.fromarray(work), gen, orig, paint

    def test_covered_arms_keep_their_own_sleeves(self, monkeypatch):
        monkeypatch.setitem(pk.FIXES, "own_sleeves", True)  # off by default since 2 Dec 2026 (skin_arms)
        out, work, gen, orig, paint = self._case()
        report: set[str] = set()
        fixed, _ = pk.fix_generated(out, work, gen, orig, paint, "upper_body", report=report)
        assert np.asarray(fixed)[500, 205].mean() < 60 and "own_sleeves" in report
        off, _ = pk.fix_generated(out, work, gen, orig, paint, "upper_body", off=("own_sleeves",))
        assert np.asarray(off)[500, 205].mean() > 140

    def test_a_few_arm_pixels_by_the_hands_are_left_alone(self, monkeypatch):
        monkeypatch.setitem(pk.FIXES, "own_sleeves", True)
        out, work, gen, orig, paint = self._case(arm_share_rows=(318, 330))
        report: set[str] = set()
        pk.fix_generated(out, work, gen, orig, paint, "upper_body", report=report)
        assert "own_sleeves" not in report


class TestSkinArms:
    """2 Dec 2026, the user's choice: bare arms drawn over covered arms, in the person's own skin tone."""

    def _case(self):
        out, work, gen, orig, paint = TestOwnSleeves()._case()
        o = np.asarray(out).copy()
        o[300:660, 520:590] = (205, 160, 130)  # the other drawn bare arm
        out = Image.fromarray(o)
        w = np.asarray(work).copy()
        w[80:180, 320:440] = (120, 80, 60)  # the face in the photo: a deeper skin tone than the drawn arm
        return out, Image.fromarray(w), gen, orig, paint

    def test_drawn_arms_take_the_persons_own_skin_tone_and_keep_their_shading(self):
        out, work, gen, orig, paint = self._case()
        o = np.asarray(out).copy()
        o[400:420, 170:240] = (185, 140, 110)  # a fold: darker than the rest of the drawn arm
        report: set[str] = set()
        fixed, _ = pk.fix_generated(Image.fromarray(o), work, gen, orig, paint, "upper_body", report=report)
        f = np.asarray(fixed).astype(int)
        assert "skin_arms" in report and "own_sleeves" not in report
        assert np.abs(f[500, 205] - (120, 80, 60)).max() < 18  # the face's tone, not the model's peach
        assert f[410, 205].mean() < f[500, 205].mean() - 8  # the fold stays darker
        assert np.asarray(fixed)[30, 30].tolist() == [200, 200, 200]  # nothing else touched

    def test_switched_off_leaves_the_drawn_arms(self):
        out, work, gen, orig, paint = self._case()
        fixed, _ = pk.fix_generated(out, work, gen, orig, paint, "upper_body", off=("skin_arms",))
        assert np.asarray(fixed)[500, 205].tolist() == [205, 160, 130]

    def test_already_the_right_tone_is_left_alone(self):
        out, work, gen, orig, paint = self._case()
        w = np.asarray(work).copy()
        w[80:180, 320:440] = (205, 160, 130)
        report: set[str] = set()
        pk.fix_generated(out, Image.fromarray(w), gen, orig, paint, "upper_body", report=report)
        assert "skin_arms" not in report


class TestFaceCover:
    def _parse(self):
        p = np.zeros((512, 384), np.uint8)
        p[40:110, 160:220] = pk.FACE
        p[85:110, 165:215] = pk.SCARF  # a face mask (m06), above the shoulders
        p[120:330, 120:260] = pk.UPPER
        p[150:250, 230:255] = pk.SCARF  # a dupatta over the chest only
        kp = np.zeros((18, 2))
        kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (130, 120), (250, 120)
        return p, kp

    def test_a_face_mask_is_kept_a_dupatta_on_the_chest_is_not(self):
        p, kp = self._parse()
        keep = pk.keep_mask(p, kp)
        assert keep[95, 190] and not keep[200, 240]
        assert not pk.keep_mask(p, kp, off=("keep_face_cover",))[95, 190]  # switched off: repainted as before

    def test_a_hijab_is_kept_whole_with_its_drape(self):
        p, kp = self._parse()
        p[60:260, 215:240] = pk.SCARF  # from beside the face down over the chest, one piece
        cover = pk.face_cover(p, kp)
        assert cover[70, 225] and cover[240, 225]

    def test_nothing_without_the_shoulders(self):
        p, _ = self._parse()
        assert not pk.face_cover(p, np.zeros((18, 2))).any()


class TestBottomColour:
    def test_off_by_default_until_a_gpu_run_confirms_it(self):
        assert pk.FIXES["bottom_colour"] is False
        assert pk.bottom_caption("black exclusive kameez shalwar", "shalwar") == \
            "black exclusive kameez shalwar, loose baggy shalwar gathered at the ankle"

    def test_when_on_the_shalwar_takes_the_outfits_colour(self, monkeypatch):
        monkeypatch.setitem(pk.FIXES, "bottom_colour", True)
        c = pk.bottom_caption("black exclusive kameez shalwar", "shalwar")
        assert c.endswith("loose baggy black shalwar gathered at the ankle")
        assert pk.bottom_caption(c, "shalwar") == c  # once
        assert pk.bottom_caption("printed lawn suit with trousers", "straight").endswith("straight trousers")
        assert pk.outfit_colour("off white chikankari kurta") == "off white"


class TestUserBlackSweatshirt:
    """1 Dec 2026, the user's own try-on: a black sweatshirt looked painted on (flat, no line between the
    sleeves and the body), and the road showed through at the waist."""

    def test_trousers_the_model_drew_itself_are_never_trimmed(self):
        gen, orig, paint, kp = _kameez_under_polo()
        gen[300:400, 100:280] = pk.PANTS  # this time the model drew trousers, not a skirt
        _, outside = pk.trouser_band(gen, orig, paint, kp)
        assert not outside.any()

    def test_too_little_of_their_trousers_to_measure_changes_nothing(self):
        gen, orig, paint, kp = _kameez_under_polo()
        orig[404:] = 0  # the photo window ends at the thighs: 4 rows of their trousers
        inside, outside = pk.trouser_band(gen, orig, paint, kp)
        assert not inside.any() and not outside.any()

    @staticmethod
    def _folds(img, amplitude, base):
        """Vertical folds (a sine across the width) of `amplitude` around lightness `base`, RGB."""
        h, w = img
        x = np.linspace(0, 12 * np.pi, w)
        v = np.clip(base + amplitude * np.sin(x)[None, :].repeat(h, 0), 0, 255).astype(np.uint8)
        return np.stack([v, v, v], axis=2)

    def test_a_flat_dark_drawing_gets_the_products_folds_and_lightness(self):
        product = np.full((512, 384, 3), 255, np.uint8)
        product[60:460, 60:324] = self._folds((400, 264), 30, 55)  # the real fabric: charcoal, clear folds
        out = self._folds((1024, 768), 5, 25)  # the model's: near black, faint folds
        region = np.zeros((1024, 768), bool)
        region[100:900, 100:668] = True
        toned = pk.garment_tone(out, region, Image.fromarray(product))
        import cv2

        lab = lambda a: cv2.cvtColor(a, cv2.COLOR_RGB2LAB)[..., 0].astype(float)  # noqa: E731
        assert pk._fold_contrast(lab(toned), region, 1024) > 1.8 * pk._fold_contrast(lab(out), region, 1024)
        assert lab(toned)[region].mean() > lab(out)[region].mean() + 3  # lifted towards the product
        assert np.array_equal(toned[:60], out[:60])  # well outside the garment: every pixel untouched

    def test_a_drawing_as_contrasty_as_the_product_is_left_alone(self):
        product = np.full((512, 384, 3), 255, np.uint8)
        product[60:460, 60:324] = self._folds((400, 264), 20, 120)
        out = self._folds((1024, 768), 45, 120)  # the drawing's folds already stronger than the product's
        region = np.zeros((1024, 768), bool)
        region[100:900, 100:668] = True
        assert pk.garment_tone(out, region, Image.fromarray(product)) is out
