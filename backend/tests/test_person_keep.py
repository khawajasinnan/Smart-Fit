"""Keeping the person in a try-on (services/tryon/person_keep.py, garment_prep.py), 21 Nov 2026."""

import numpy as np
import pytest
from PIL import Image

from services.tryon import garment_prep as gp
from services.tryon import person_keep as pk


def _body(h=512, w=384, torso=(110, 274), arms=True):
    """A made-up parse map: head, torso in a t-shirt, arms at the sides, legs in trousers."""
    p = np.zeros((h, w), dtype=np.uint8)
    p[20:60, 160:224] = pk.HAIR
    p[50:110, 165:219] = pk.FACE
    p[110:300, torso[0]:torso[1]] = pk.UPPER
    if arms:
        p[120:330, torso[0] - 30:torso[0]] = pk.LEFT_ARM
        p[120:330, torso[1]:torso[1] + 30] = pk.RIGHT_ARM
    p[300:500, 130:254] = pk.PANTS
    return p


def _keypoints(h=512):
    kp = np.zeros((18, 2))
    kp[pk.R_SHOULDER], kp[pk.L_SHOULDER] = (120, 118), (264, 118)
    kp[pk.R_ELBOW], kp[pk.L_ELBOW] = (95, 220), (289, 220)
    kp[pk.R_WRIST], kp[pk.L_WRIST] = (95, 300), (289, 300)
    kp[pk.R_HIP], kp[pk.L_HIP] = (160, 300), (224, 300)
    return kp


class TestZoom:
    def test_a_t_shirt_area_is_zoomed_with_room_for_the_chin_and_3_to_4(self):
        mask = np.zeros((1024, 768), dtype=np.uint8)
        mask[230:600, 200:568] = 255  # shoulders to hips
        x0, y0, x1, y1 = pk.zoom_box(mask)
        assert y0 < 230 / 1024 and y1 > 600 / 1024  # the whole garment area, with a margin
        assert (y1 - y0) < 0.75  # zoomed in
        assert abs((x1 - x0) * 768 / ((y1 - y0) * 1024) - 0.75) < 0.01  # 3:4 in pixels
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1

    def test_no_zoom_when_the_garment_fills_the_photo(self):
        mask = np.zeros((1024, 768), dtype=np.uint8)
        mask[60:1000, 100:668] = 255
        assert pk.zoom_box(mask) is None

    def test_never_more_than_max_zoom(self):
        mask = np.zeros((1024, 768), dtype=np.uint8)
        mask[400:450, 350:420] = 255  # a tiny area
        x0, y0, x1, y1 = pk.zoom_box(mask)
        assert y1 - y0 >= 1 / pk.MAX_ZOOM - 1e-6

    def test_empty_mask(self):
        assert pk.zoom_box(np.zeros((10, 10))) is None


class TestKeep:
    def test_the_head_and_both_hands_are_kept_the_torso_is_not(self):
        parse = _body()
        keep = pk.keep_mask(parse, _keypoints())
        assert keep[80, 190] and keep[30, 190]  # face, hair
        assert not keep[200, 190]  # torso: the new garment goes there
        # hands: arm pixels past the wrists (y 300 .. 330 in the made-up arms)
        assert keep[320, 95] and keep[320, 289]
        assert not keep[200, 95]  # the upper arm can get a sleeve

    def test_no_keypoints_keeps_the_head_only(self):
        keep = pk.keep_mask(_body(), None)
        assert keep[80, 190] and not keep[320, 95]


class TestBodyWidth:
    def test_a_narrower_generated_body_is_widened_back(self):
        orig = _body(torso=(110, 274))  # outline with the arms: 80..304 = 224 px
        gen = _body(torso=(120, 264))  # 90..294 = 204 px: the model slimmed the body
        scale = pk.body_scale(orig, gen, rows=(130, 290))
        assert scale[200] == pytest.approx(224 / 204, rel=0.03)
        assert scale[400] == pytest.approx(1.0)  # outside the torso rows: untouched

    def test_long_sleeves_swapped_for_bare_arms_is_not_a_slimmer_body(self):
        # 24 Nov 2026: a long coat (arms inside its sleeves, parsed as clothing) against a tee with
        # bare arms read as a 25% slimmer torso, and the tee was stretched 25% wide
        coat = _body(torso=(80, 304), arms=False)
        tee = _body(torso=(110, 274))  # the same outline: tee in the middle, bare arms beside it
        assert np.allclose(pk.body_scale(coat, tee, rows=(130, 290)), 1.0)

    def test_a_loose_garment_is_not_taken_for_the_body(self):
        wide_coat = _body(torso=(60, 324), arms=False)  # far wider than the body under it
        tee = _body(torso=(110, 274))  # 224 px outline
        body = np.zeros((512, 384), dtype=bool)
        body[110:330, 82:302] = True  # DensePose's body: 220 px
        assert pk.body_scale(wide_coat, tee, rows=(130, 290)).max() > 1.1  # without it: stretched
        assert pk.body_scale(wide_coat, tee, rows=(130, 290), body=body).max() < 1.06

    def test_never_narrowed_and_capped(self):
        orig = _body(torso=(130, 254))
        wider = _body(torso=(100, 284))
        assert np.allclose(pk.body_scale(orig, wider), 1.0)
        tiny = _body(torso=(180, 204))
        assert pk.body_scale(_body(), tiny, rows=(130, 290)).max() <= pk.MAX_WIDEN + 1e-9

    def test_widening_moves_pixels_outward_about_the_torso_centre(self):
        gen_parse = _body(torso=(130, 254))
        a = np.zeros((512, 384, 3), dtype=np.uint8)
        a[110:300, 130:254] = (200, 30, 30)  # the red garment
        scale = np.ones(512)
        scale[150:250] = 1.3
        out = np.asarray(pk.widen_to_body(Image.fromarray(a), gen_parse, scale))
        assert out[200, 120, 0] == 200  # left of the old edge: garment now
        assert out[200, 125, 0] == 200 and out[100, 120, 0] == 0  # rows outside the band untouched


class TestCompose:
    def test_only_the_garment_area_changes_and_the_rest_is_the_original_at_full_size(self):
        orig = Image.new("RGB", (1536, 2048), (10, 200, 10))
        gen = Image.new("RGB", (768, 1024), (200, 10, 10))
        paint = np.zeros((512, 384), dtype=bool)
        paint[150:300, 100:284] = True
        keep = np.zeros_like(paint)
        keep[150:170, 170:214] = True  # e.g. the beard under the chin
        alpha = pk.blend_alpha(paint, keep, (1536, 2048))
        out = pk.compose(orig, gen, alpha)
        assert out.size == (1536, 2048)
        a = np.asarray(out)
        assert tuple(a[900, 760]) == (200, 10, 10)  # inside the garment area: generated
        assert tuple(a[100, 100]) == (10, 200, 10)  # outside: the original pixel
        assert tuple(a[635, 768]) == (10, 200, 10)  # kept region: the original pixel

    def test_compose_into_a_zoomed_box(self):
        orig = Image.new("RGB", (1000, 1000), (0, 0, 255))
        gen = Image.new("RGB", (768, 1024), (255, 0, 0))
        alpha = Image.new("L", (768, 1024), 255)
        out = np.asarray(pk.compose(orig, gen, alpha, box=(200, 100, 500, 500)))
        assert tuple(out[300, 300]) == (255, 0, 0) and tuple(out[50, 50]) == (0, 0, 255)

    def test_background_the_model_repainted_around_the_body_is_the_original(self):
        paint = np.ones((512, 384), dtype=bool)
        person = np.zeros_like(paint)
        person[100:400, 100:284] = True
        alpha = np.asarray(pk.blend_alpha(paint, np.zeros_like(paint), (384, 512), person=person))
        assert alpha[250, 190] > 200 and alpha[20, 20] == 0


class TestGarmentPrep:
    def _model_photo(self):
        """A model in a green kurta with a cream band collar, face on top, legs below."""
        img = np.full((512, 384, 3), 240, dtype=np.uint8)
        parse = np.zeros((512, 384), dtype=np.uint8)
        parse[30:90, 160:224] = pk.FACE
        parse[90:380, 110:274] = pk.UPPER
        img[90:380, 110:274] = (90, 130, 90)  # green body
        img[90:104, 165:219] = (236, 226, 200)  # cream collar
        parse[380:500, 140:244] = pk.PANTS
        img[380:500, 140:244] = (250, 250, 250)
        return Image.fromarray(img), parse

    def test_a_model_photo_is_cut_down_to_the_garment_on_white(self):
        photo, parse = self._model_photo()
        out = gp.extract(photo, parse, "upper_body")
        assert out is not None and out.size == (768, 1024)
        a = np.asarray(out)
        assert tuple(a[5, 5]) == (255, 255, 255)  # white around it
        assert (np.abs(a.astype(int) - (90, 130, 90)).sum(axis=2) < 30).mean() > 0.3  # mostly the garment

    def test_a_flat_lay_is_left_as_it_is(self):
        parse = np.zeros((512, 384), dtype=np.uint8)
        parse[100:400, 100:284] = pk.UPPER
        assert gp.extract(Image.new("RGB", (384, 512), "white"), parse, "upper_body") is None

    def test_the_contrast_collar_is_named_for_the_caption(self):
        photo, parse = self._model_photo()
        colour = gp.collar_colour(photo, parse, "upper_body")
        assert colour == "cream"
        assert gp.with_collar("embroidered kurta", colour) == "embroidered kurta with cream collar"
        assert gp.with_collar("kurta with ban collar", colour) == "kurta with ban collar"  # already said

    def test_leaves_the_parsing_took_for_garment_go_with_the_person_cut_out(self):
        """22 Nov 2026: leaves behind the shoulder, close to the kurta's green, stayed in the garment
        and were drawn as green moss; the cut-out of the model leaves them out."""
        photo, parse = self._model_photo()
        a = np.asarray(photo).copy()
        a[90:200, 96:110] = (50, 90, 40)  # leaves just beside the shoulder ...
        parse[90:200, 96:110] = pk.UPPER  # ... that the parsing counted as kurta
        matte = (parse > 0).astype(np.float32)
        matte[:, :110] = 0  # the cut-out: the model only
        plain = np.asarray(gp.extract(Image.fromarray(a), parse, "upper_body")).astype(int)
        cut = np.asarray(gp.extract(Image.fromarray(a), parse, "upper_body", matte=matte)).astype(int)
        leafy = lambda img: (np.abs(img - (50, 90, 40)).sum(axis=2) < 30).sum()  # noqa: E731
        assert leafy(plain) > 500 and leafy(cut) < 50
        assert (np.abs(cut - (90, 130, 90)).sum(axis=2) < 30).mean() > 0.3  # the garment itself stays
        lost = np.zeros_like(matte)  # a cut-out that lost the garment is not used
        assert leafy(np.asarray(gp.extract(Image.fromarray(a), parse, "upper_body", matte=lost)).astype(int)) > 500

    def test_props_beside_the_garment_are_blanked_and_a_collar_parsed_as_background_is_kept(self):
        """21 Nov 2026: a crop kept plants and a statue; the outline alone lost the cream collar."""
        photo, parse = self._model_photo()
        parse[90:104, :] = 0  # the cream collar parsed as background
        a = np.asarray(photo).copy()
        a[400:480, 250:272] = (40, 60, 40)  # a dark statue beside the trousers (background)
        out = np.asarray(gp.extract(Image.fromarray(a), parse, "dresses")).astype(int)
        assert (np.abs(out - (40, 60, 40)).sum(axis=2) < 40).sum() == 0
        assert (np.abs(out - (236, 226, 200)).sum(axis=2) < 30).sum() > 200  # the collar is there
        assert gp.collar_colour(Image.fromarray(a), parse, "upper_body") == "cream"

    def test_leaves_caught_along_the_edge_are_trimmed(self):
        """21 Nov 2026: the parsing called leaves beside the shoulders kurta; the try-on drew leaves."""
        img = np.full((400, 300, 3), (60, 120, 50), dtype=np.uint8)  # plants all around
        img[100:300, 80:220] = (134, 137, 116)  # grey-green kurta
        img[100:300, 220:232] = (70, 125, 55)  # leaves the parsing took for kurta
        garment = np.zeros((400, 300), dtype=bool)
        garment[100:300, 80:232] = True
        out = gp.drop_fringe(img, garment)
        assert not out[200, 226] and out[200, 150] and out[200, 215]

    def test_a_contrast_border_of_the_garment_itself_stays(self):
        img = np.full((400, 300, 3), (220, 200, 170), dtype=np.uint8)  # beige wall
        img[100:300, 80:220] = (245, 245, 242)  # white kurta
        img[285:300, 80:220] = (128, 20, 40)  # maroon embroidered hem
        garment = np.zeros((400, 300), dtype=bool)
        garment[100:300, 80:220] = True
        out = gp.drop_fringe(img, garment)
        assert out[292, 150] and out[292, 85]  # the border is kept, to its corner

    def test_a_top_alone_leaves_the_trousers_out(self):
        photo, parse = self._model_photo()
        out = np.asarray(gp.extract(photo, parse, "upper_body")).astype(int)
        top = np.asarray(gp.extract(photo, parse, "dresses")).astype(int)
        green = lambda x: (np.abs(x - (90, 130, 90)).sum(axis=2) < 30).mean()  # noqa: E731
        assert green(out) > green(top)  # the top fills more of the picture without the trousers

    def test_a_collar_in_the_garment_colour_is_not_mentioned(self):
        photo, parse = self._model_photo()
        a = np.asarray(photo).copy()
        a[90:104, 165:219] = (90, 130, 90)
        assert gp.collar_colour(Image.fromarray(a), parse, "upper_body") is None
        assert gp.collar_colour(photo, parse, "lower_body") is None


class TestPaintMaskAndColours:
    def test_the_mask_covers_all_the_old_clothes_but_never_the_head_or_hands(self):
        parse = _body()
        idm_mask = np.zeros(parse.shape, dtype=bool)
        idm_mask[120:290, 120:264] = True  # IDM-VTON's mask misses the t-shirt's edges
        keep = pk.keep_mask(parse, _keypoints())
        grown = pk.paint_mask(idm_mask, parse, "upper_body", keep)
        assert grown[200, 112] and grown[200, 272]  # the old t-shirt's edges are covered now
        assert not grown[400, 190]  # the trousers stay for a top
        assert pk.paint_mask(idm_mask, parse, "dresses", keep)[400, 190]  # ...and go for a suit
        assert not grown[80, 190]  # never the face

    def test_a_long_sleeve_may_cover_the_forearm_but_not_the_hand(self):
        parse = _body()
        keep = pk.keep_mask(parse, _keypoints())
        empty = np.zeros(parse.shape, dtype=bool)
        sleeved = pk.paint_mask(empty, parse, "upper_body", keep, long_sleeve=True)
        assert sleeved[250, 95] and not sleeved[320, 95]  # forearm yes, hand no
        assert not pk.paint_mask(empty, parse, "upper_body", keep)[250, 95]  # short sleeve: no

    def test_the_clean_plate_is_built_from_the_background_never_the_skin(self):
        """21 Nov 2026: the hands' colour bled into the gap between arm and body as a pink smear."""
        img = np.full((512, 384, 3), 200, dtype=np.uint8)  # grey wall
        person = np.zeros((512, 384), dtype=bool)
        person[100:450, 120:264] = True
        img[person] = (110, 60, 40)  # brown t-shirt
        img[300:340, 120:150] = (200, 140, 120)  # a hand at the edge of the body
        plate = np.asarray(pk.clean_plate(Image.fromarray(img), person)).astype(int)
        assert np.abs(plate[320, 160] - 200).max() < 25  # wall-coloured next to the hand
        assert np.abs(plate[250, 190] - 200).max() < 25
        assert (plate[20, 20] == 200).all()  # outside the person it is the photo itself
        holes = np.zeros((512, 384), dtype=bool)
        holes[200:260, 150:200] = True
        laid = np.asarray(pk.lay_holes(Image.fromarray(img), Image.fromarray(plate.astype(np.uint8)), holes)).astype(int)
        assert np.abs(laid[230, 175] - 200).max() < 25 and tuple(laid[400, 200]) == (110, 60, 40)

    def test_the_plate_takes_any_inpainter_and_covers_the_soft_edge_of_the_old_clothes(self):
        """22 Nov 2026: a 384x512 outline left the old t-shirt's dark edge outside the rebuild, and it
        was smeared into the wall as grey bands. Now the outline is grown at full size; LaMa (GPU) or
        Telea does the rebuilding through the same call, and the shoes stay as they are."""
        img = np.full((1024, 768, 3), 220, dtype=np.uint8)  # white wall
        img[200:900, 240:528] = (110, 60, 40)  # brown t-shirt
        img[200:900, 528:536] = (160, 140, 130)  # its soft edge, which the coarse parsing misses
        parse = np.zeros((512, 384), dtype=np.uint8)
        parse[100:450, 120:264] = pk.UPPER
        parse[450:480, 130:180] = pk.LEFT_SHOE
        seen = {}

        def flat_wall(rgb, mask):  # a stand-in inpainter: records what it was asked to fill
            seen["shape"], seen["mask"] = rgb.shape, mask.copy()
            out = rgb.copy()
            out[mask > 0] = (220, 220, 220)
            return out

        plate = np.asarray(pk.clean_plate(Image.fromarray(img), pk.plate_person(parse), inpaint=flat_wall, max_side=512))
        assert seen["shape"][0] % 8 == 0 and seen["shape"][1] % 8 == 0 and max(seen["shape"][:2]) <= 512
        assert np.abs(plate[500, 532].astype(int) - 220).max() < 10  # the soft edge is rebuilt too
        assert (plate[40, 40] == 220).all() and (plate[930, 290] == img[930, 290]).all()  # wall, shoe as they were
        assert not pk.plate_person(parse)[460, 150]  # the shoe is not rebuilt away

    def test_the_cut_out_decides_the_garment_edge_and_the_models_shadow_is_not_shown(self):
        """22 Nov 2026: the parsing counted the model's grey shadow beside a sleeve as garment."""
        paint = np.zeros((512, 384), dtype=bool)
        paint[100:400, 100:300] = True
        gen_parse = np.zeros((512, 384), dtype=np.uint8)
        gen_parse[100:400, 100:292] = pk.UPPER  # 8 px of shadow parsed as garment
        matte = np.zeros((512, 384), dtype=np.float32)
        matte[100:400, 100:284] = 1  # the cut-out: the garment only
        none = np.zeros_like(paint)
        assert pk.matte_agrees(matte, gen_parse)
        a = np.asarray(pk.blend_alpha(paint, none, (384, 512), person=pk._grow(gen_parse > 0, 1), matte=matte))
        assert a[250, 288] == 0 and a[250, 200] == 255 and a[250, 280] > 200
        lost = matte.copy()
        lost[100:400, 100:200] = 0  # a cut-out that lost half the garment is not trusted
        assert not pk.matte_agrees(lost, gen_parse)

    def test_the_leftover_grey_is_found_at_the_models_size_with_its_soft_rim(self):
        """22 Nov 2026: found at 384x512 the grey's edge was stepped, and its soft rim stayed as an outline."""
        gen = np.full((1024, 768, 3), 225, dtype=np.uint8)  # wall
        gen[200:800, 240:480] = (245, 245, 242)  # white trousers
        gen[200:800, 480:560] = 127  # the leftover grey
        gen[200:800, 560:566] = 175  # its soft rim into the wall
        paint = np.zeros((512, 384), dtype=bool)
        paint[90:410, 100:300] = True
        kurta = Image.new("RGB", (96, 128), "white")
        kurta.paste((134, 137, 116), (20, 10, 76, 120))
        leak = pk.grey_leak(Image.fromarray(gen), kurta, paint, size=(768, 1024))
        assert leak.shape == (1024, 768)
        assert leak[500, 520] and leak[500, 563]  # the grey and its rim
        assert not leak[500, 470] and not leak[500, 590]  # never the white trousers or the wall

    def test_the_painted_area_fades_out_only_where_the_person_goes_on_past_it(self):
        """22 Nov 2026: an arm drawn up to the edge of the painted area was half faded into the wall
        (a white smear); below a new top the fade must stay, or a seam shows across the jeans."""
        paint = np.zeros((512, 384), dtype=bool)
        paint[100:300, 100:284] = True  # a new top
        orig = np.zeros((512, 384), dtype=bool)
        orig[100:480, 100:284] = True  # the person: the jeans go on below the painted area
        matte = np.zeros((512, 384), dtype=np.float32)
        matte[100:480, 100:284] = 1  # the new picture's person reaches every edge of the painted area
        none = np.zeros_like(paint)
        a = np.asarray(pk.blend_alpha(paint, none, (384, 512), matte=matte, beyond=orig)).astype(int)
        assert a[200, 102] > 230  # the side against the wall: crisp, the garment to its edge
        assert 30 < a[298, 190] < 225  # the bottom, over the jeans: a soft fade
        soft = np.asarray(pk.blend_alpha(paint, none, (384, 512), matte=matte)).astype(int)
        assert soft[200, 102] < a[200, 102]  # without `beyond` (old behaviour) the side fades too

    def test_a_thin_sliver_left_beside_the_removed_grey_goes_but_the_garment_stays(self):
        """22 Nov 2026: the leftover grey's darker outer edge stayed as a line on the ground."""
        paint = np.zeros((512, 384), dtype=bool)
        paint[100:450, 100:300] = True
        none = np.zeros_like(paint)
        # composed at the photo's size, 1536x2048, with a sharp cut-out (BiRefNet's is 1024 px)
        matte = np.zeros((2048, 1536), dtype=np.float32)
        matte[400:1800, 400:1048] = 1  # trousers (..1000) + the grey (1000..1040) + its 4 px edge beyond
        never = np.zeros((512, 384), dtype=bool)
        never[100:450, 250:260] = True  # the grey, found at 384x512 (1000..1040 at full size)
        a = np.asarray(pk.blend_alpha(paint, none, (1536, 2048), never=never, matte=matte)).astype(int)
        assert a[1200, 600] == 255 and a[1200, 960] > 200  # the trousers, up to near their edge
        assert a[1200, 1020] < 10 and a[1200, 1046] < 10  # the grey and the sliver beyond it

    def test_a_suit_drawn_full_length_gets_a_detail_window_on_the_top(self):
        parse = np.zeros((512, 384), dtype=np.uint8)
        parse[40:100, 160:224] = pk.FACE
        parse[100:300, 110:274] = pk.DRESS  # kurta
        parse[300:490, 140:244] = pk.PANTS  # trousers to the ankles
        box = pk.detail_box(parse)
        assert box is not None
        x0, y0, x1, y1 = box
        assert y0 < 100 / 512 and y1 >= 300 / 512  # the whole kurta, collar to hem
        assert y1 - y0 < 0.75  # zoomed in
        assert abs((x1 - x0) * 384 / ((y1 - y0) * 512) - 0.75) < 0.02  # 3:4
        assert pk.detail_box(np.zeros((512, 384), dtype=np.uint8)) is None

    def test_the_garment_meets_the_beard_and_hands_with_a_hard_edge(self):
        """21 Nov 2026: a soft edge there showed the clean background as a white rim."""
        paint = np.zeros((512, 384), dtype=bool)
        paint[110:400, 100:284] = True
        keep = np.zeros((512, 384), dtype=bool)
        keep[50:110, 165:219] = True  # the beard, right above the garment
        alpha = np.asarray(pk.blend_alpha(paint, keep, (768, 1024)))
        assert alpha[224, 384] > 240  # 4 px below the beard: all garment
        assert alpha[212, 384] == 0  # 8 px inside the beard: all the user's own
        assert alpha[600, 384] == 255 and alpha[600, 20] == 0

    def test_the_soft_outer_edge_shows_the_garment_but_not_the_models_glow(self):
        paint = np.zeros((512, 384), dtype=bool)
        paint[100:400, 100:300] = True
        person = np.zeros((512, 384), dtype=bool)
        person[100:400, 100:292] = True  # the parsing took the model's grey glow for the person
        gen = np.full((512, 384, 3), 200, dtype=np.uint8)
        gen[100:400, 100:284] = (90, 130, 90)  # garment
        gen[100:400, 284:292] = (192, 192, 192)  # glow, nearly the wall's colour
        base = Image.new("RGB", (384, 512), (200, 200, 200))
        none = np.zeros_like(paint)
        plain = np.asarray(pk.blend_alpha(paint, none, (384, 512), person=person))
        fine = np.asarray(pk.blend_alpha(paint, none, (384, 512), person=person, gen=Image.fromarray(gen), base=base))
        assert plain[250, 290] > 60 and fine[250, 290] < 20  # the glow is gone
        assert fine[250, 200] == 255 and fine[250, 282] > 240  # the garment and its edge stay

    def test_a_grey_shadow_beside_the_garment_goes_but_white_trousers_on_a_grey_floor_stay(self):
        """21 Nov 2026: a stepped grey band along the shoulders (the model's soft shadow)."""
        paint = np.zeros((512, 384), dtype=bool)
        paint[100:400, 100:300] = True
        person = np.zeros((512, 384), dtype=bool)
        person[100:400, 100:292] = True
        none = np.zeros_like(paint)
        gen = np.full((512, 384, 3), 235, dtype=np.uint8)  # white wall
        gen[100:400, 100:284] = (120, 132, 110)  # green kurta
        gen[100:400, 284:292] = (190, 190, 190)  # the model's grey shadow
        base = Image.new("RGB", (384, 512), (235, 235, 235))
        a = np.asarray(pk.blend_alpha(paint, none, (384, 512), person=person, gen=Image.fromarray(gen), base=base))
        assert a[250, 290] < 30 and a[250, 281] > 220
        gen2 = np.full((512, 384, 3), 150, dtype=np.uint8)  # grey floor
        gen2[100:400, 100:292] = (245, 245, 240)  # white trousers, edge and all
        a2 = np.asarray(pk.blend_alpha(paint, none, (384, 512), person=person, gen=Image.fromarray(gen2),
                                       base=Image.new("RGB", (384, 512), (150, 150, 150))))
        assert a2[250, 289] > 200  # the trousers keep their edge

    def test_the_models_leftover_mask_grey_is_found_but_a_grey_garment_is_not(self):
        """21 Nov 2026: IDM-VTON left its flat 127 grey in a 60 px band beside the shoulders."""
        rng = np.random.default_rng(0)
        gen = np.full((512, 384, 3), 215, dtype=np.uint8)
        gen[100:400, 120:280] = np.clip(rng.normal((134, 137, 116), 12, (300, 160, 3)), 0, 255)  # textured kurta
        gen[100:400, 100:120] = 127  # the leftover grey
        gen[200:203, 199:202] = 127  # a grey button
        paint = np.zeros((512, 384), dtype=bool)
        paint[90:410, 90:300] = True
        kurta = Image.new("RGB", (96, 128), "white")
        kurta.paste((134, 137, 116), (20, 10, 76, 120))
        leak = pk.grey_leak(Image.fromarray(gen), kurta, paint)
        assert leak[250, 110] and not leak[250, 200] and not leak[201, 200] and not leak[50, 50]
        grey_tee = Image.new("RGB", (96, 128), "white")
        grey_tee.paste((125, 125, 125), (20, 10, 76, 120))
        assert not pk.grey_leak(Image.fromarray(gen), grey_tee, paint).any()

    def test_the_clean_plate_never_reaches_into_what_is_kept(self):
        img = Image.new("RGB", (384, 512), (150, 100, 80))
        plate = Image.new("RGB", (384, 512), (230, 230, 230))
        holes = np.zeros((512, 384), dtype=bool)
        holes[200:300, 100:200] = True
        keep = np.zeros((512, 384), dtype=bool)
        keep[200:300, 200:260] = True  # a hand right beside the hole
        out = np.asarray(pk.lay_holes(img, plate, holes, keep)).astype(int)
        assert tuple(out[250, 150]) == (230, 230, 230) and tuple(out[250, 201]) == (150, 100, 80)

    def test_densepose_hands_keep_the_whole_hand_but_never_a_sleeve_cuff(self):
        parse = _body()
        hands = np.zeros(parse.shape, dtype=bool)
        hands[300:332, 50:120] = True  # the whole fist, wider than the keypoints' guess
        assert not pk.keep_mask(parse, _keypoints())[318, 55]  # its edge, unlabelled, beyond the disk
        keep = pk.keep_mask(parse, _keypoints(), hands)
        assert keep[318, 55] and keep[320, 95]
        parse[240:312, 80:110] = pk.UPPER  # an old long sleeve, its cuff over the wrist
        cuff = pk.keep_mask(parse, _keypoints(), hands)
        assert not cuff[305, 95] and cuff[320, 95]  # the cuff gets repainted, the hand stays
        assert not cuff[318, 132]  # nothing beside the hand

    def test_a_patch_misread_inside_a_kept_hand_is_kept_too(self):
        # 22 Nov 2026: the back of a hand read as the t-shirt left a hole; the rebuilt wall showed there
        parse = _body()
        hands = np.zeros(parse.shape, dtype=bool)
        hands[300:332, 50:120] = True
        parse[312:322, 85:100] = pk.UPPER  # enclosed by the hand on every side
        keep = pk.keep_mask(parse, _keypoints(), hands)
        assert keep[316, 92]
        big = np.zeros((100, 100), dtype=bool)
        big[10:90, 10:90] = True
        big[20:80, 20:80] = False  # a large enclosed area is not a misread patch: left alone
        assert not pk.fill_holes(big)[50, 50]

    def test_masks_come_up_to_full_size_with_smooth_edges(self):
        m = np.zeros((8, 8), dtype=bool)
        m[2:6, 2:6] = True
        up = pk.smooth_up(m, (64, 64))
        assert up.shape == (64, 64) and up[32, 32] > 0.99 and up[2, 2] < 0.01
        edge = up[32, :]  # across the square's edge the weight rises gradually, not in one 8 px step
        assert 0.05 < edge[14] < 0.95 or 0.05 < edge[15] < 0.95 or 0.05 < edge[16] < 0.95
        assert pk.smooth_up(m, (8, 8)).dtype == np.float32

    def test_the_first_passs_top_is_taken_back_for_the_detail_pass(self):
        gen = np.zeros((512, 384), dtype=np.uint8)
        gen[100:300, 110:274] = pk.DRESS
        gen[300:490, 140:244] = pk.PANTS
        keep = np.zeros_like(gen, dtype=bool)
        keep[180:200, 180:200] = True  # a hand over the kurta
        a = np.asarray(pk.top_alpha(gen, keep, Image.new("L", (384, 512), 255)))
        assert a[200, 120] == 255 and a[450, 190] == 0 and a[190, 190] == 0  # top yes; trousers, hand no
        # what the detail pass keeps (a wrist in its window) is never taken back to bare wall
        wrist = np.zeros((100, 100), dtype=bool)
        wrist[40:60, 40:60] = True
        hold = pk.place(wrist, (100, 150, 200, 250), (384, 512))
        assert hold[200, 150] == 1 and hold[160, 110] == 0 and hold[10, 10] == 0
        b = np.asarray(pk.top_alpha(gen, keep, Image.new("L", (384, 512), 255), hold))
        assert b[200, 150] == 0 and b[260, 120] == 255


    def test_colours_are_brought_back_to_the_photo_where_nothing_changed(self):
        orig = Image.new("RGB", (100, 100), (200, 200, 200))
        gen = Image.new("RGB", (100, 100), (180, 185, 210))  # the model's colour drift
        untouched = np.ones((100, 100), dtype=bool)
        out = np.asarray(pk.match_colours(gen, orig, untouched)).astype(int)
        assert np.abs(out[50, 50] - 200).max() <= 1
