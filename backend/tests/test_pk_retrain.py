"""Pakistani-outfit retraining kit (25 Nov 2026): outfit table, photo pairing, data balance, the
collected-photo check, the pack's serving-identical setup, the Kaggle preparation (with a fake GPU)
and the promotion gate."""

import json
from pathlib import Path
from types import SimpleNamespace as P

import numpy as np
import pytest
from PIL import Image

from services.tryon import person_keep
from services.tryon.lora import build_pakistani_pack as bp
from services.tryon.lora.pk_outfits import (
    BY_KEY,
    OUTFITS,
    View,
    balance,
    choose_pairs,
    classify,
    dhash,
    heldout_count,
    near_duplicates,
    pk_gate,
)

# ── the outfit table ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("name", "category", "gender", "key"), [
    ("Embroidered Kameez with Gharara", "3 piece", "women", "gharara"),
    ("Organza Sharara Suit", "pret", "women", "sharara"),
    ("Bridal Lehnga Choli", "formal", "women", "lehenga"),
    ("Banarsi Silk Saree", "formal", "women", "saree"),
    ("Cotton Dhoti Kurta", "eastern", "men", "dhoti_chola"),
    ("Ajrak Printed Kurta", "kurta", "women", "sindhi"),
    ("Phulkari Dupatta Suit", "pret", "women", "punjabi"),
    ("Navy 3 Piece Suit", "suits", "men", "pant_coat"),
    ("Slim Fit Blazer", "blazers", "men", "pant_coat"),
    ("Embroidered Sherwani", "formal", "men", "sherwani"),
    ("3 Piece Lawn Suit", "pret", "women", "womens_suit"),
    ("White Kameez Shalwar", "eastern", "men", "shalwar_kameez"),
    ("Cotton Kurta", "kurta", "men", "kurta"),
    ("Zip Hoodie", "hoodies", "men", "hoodie"),
    ("Slim Jeans", "jeans", "men", "jeans"),
    ("Graphic Tee", "t-shirts", "men", "tshirt"),
    ("Oxford Shirt", "shirts", "men", "shirt"),
    ("Ribbed Crop Top", "tops", "women", "western_top"),
    ("Cargo Pants", "trousers", "men", "trousers"),
])
def test_each_outfit_is_recognised(name, category, gender, key):
    assert classify(name, category, gender) == key


@pytest.mark.parametrize(("name", "category", "gender"), [
    ("Unstitched 3 Piece Lawn", "fabric", "women"),  # not sewn yet: never tried on
    ("Kids Kurta", "kurta", "men"),  # children's clothes
    ("Silk Turban", "accessories", "men"),  # headwear: the user's decision
    ("Leather Belt", "accessories", "men"),
    ("Floral Crop Top", "tops", "men"),  # a women's outfit on a men's product: no
])
def test_what_is_never_training_material(name, category, gender):
    assert classify(name, category, gender) is None


def test_every_rare_outfit_is_collected_and_painted_whole():
    rare = {"gharara", "sharara", "lehenga", "saree", "dhoti_chola", "balochi", "sindhi", "punjabi", "gilgiti",
            "pant_coat", "sherwani"}
    assert {o.key for o in OUTFITS if o.collect} == rare
    for key in rare:
        o = BY_KEY[key]
        assert o.slot == "dresses" and o.pairs >= 2
        assert o.bottom is None or o.bottom in {k for k, _ in person_keep.BOTTOM_CUTS}


# ── photos -> pairs ───────────────────────────────────────────────────────────────────────────────


def _kp(front=True, ankles=True, knees=True, height=1.0):
    k = np.zeros((18, 2))
    rx, lx = (140, 244) if front else (244, 140)
    k[0] = (192, 40)
    k[2], k[5] = (rx, 100), (lx, 100)
    k[8], k[11] = (160, 260 * height), (224, 260 * height)
    if knees:
        k[9], k[12] = (160, 360 * height), (224, 360 * height)
    if ankles:
        k[10], k[13] = (160, 470 * height), (224, 470 * height)
    return k


def test_person_photo_is_full_length_and_facing_the_camera():
    views = [View("back", _kp(front=False)), View("crop", _kp(knees=False, ankles=False)),
             View("front", _kp()), View("flat", None, flat=True, garment_ok=False)]
    assert choose_pairs(views, "dresses", legs=True, max_pairs=3) == [("front", "flat")]


def test_a_pair_never_uses_one_photo_twice():
    views = [View("a", _kp())]
    assert choose_pairs(views, "upper_body", legs=False, max_pairs=2) == []
    views.append(View("b", _kp(height=0.9)))
    assert choose_pairs(views, "upper_body", legs=False, max_pairs=2) == [("a", "b"), ("b", "a")]


def test_legs_painted_need_the_ankles():
    views = [View("knees", _kp(ankles=False)), View("g", None, flat=True, garment_ok=False)]
    assert choose_pairs(views, "dresses", legs=True, max_pairs=1) == []
    assert choose_pairs(views, "dresses", legs=False, max_pairs=1) == [("knees", "g")]


def test_different_pairs_use_different_garment_photos():
    views = [View("p1", _kp()), View("p2", _kp(height=0.95)), View("f1", None, flat=True), View("f2", None, flat=True)]
    pairs = choose_pairs(views, "dresses", legs=True, max_pairs=2)
    assert [g for _, g in pairs] == ["f1", "f2"]


def test_a_garment_that_cannot_be_cut_is_not_used():
    views = [View("p", _kp()), View("q", _kp(height=0.9), garment_ok=False)]
    assert choose_pairs(views, "upper_body", legs=False, max_pairs=2) == [("q", "p")]  # q: a person photo only


# ── balance, held-out, duplicates, gate ───────────────────────────────────────────────────────────


def test_rare_outfits_are_repeated_a_little_common_ones_never():
    recs = [{"outfit": "gharara"}] * 10 + [{"outfit": "shirt"}] * 400 + [{"sample_id": "dresscode:x"}] * 5
    out = balance(recs)
    assert sum(r.get("outfit") == "gharara" for r in out) == 30  # 3 copies at most
    assert sum(r.get("outfit") == "shirt" for r in out) == 400
    assert sum("outfit" not in r for r in out) == 5
    assert sum(r.get("outfit") == "sharara" for r in balance([{"outfit": "sharara"}] * 60)) == 120


def test_held_out_products_grow_with_the_outfit():
    assert [heldout_count(n) for n in (3, 8, 20, 300)] == [0, 1, 2, 3]


def test_the_same_photo_resized_is_a_duplicate():
    rng = np.random.default_rng(1)
    a = (rng.random((90, 60)) * 255).astype(np.uint8)
    b = np.asarray(Image.fromarray(a).resize((120, 180)))
    c = (rng.random((90, 60)) * 255).astype(np.uint8)
    assert near_duplicates([dhash(a), dhash(b), dhash(c)]) == {1}


def test_promote_only_if_better_on_pakistani_and_not_worse_on_dresscode():
    pk_better = {"base_lpips": 0.20, "lora_lpips": 0.18, "base_ssim": 0.80, "lora_ssim": 0.81}
    dc_same = {"base_lpips": 0.10, "lora_lpips": 0.101, "base_ssim": 0.86, "lora_ssim": 0.859}
    dc_worse = {"base_lpips": 0.10, "lora_lpips": 0.11, "base_ssim": 0.86, "lora_ssim": 0.85}
    assert pk_gate(pk_better, dc_same)[0] is True
    assert pk_gate(pk_better, dc_worse)[0] is False
    assert pk_gate(pk_better, None)[0] is False
    assert pk_gate(pk_better | {"lora_lpips": 0.21}, dc_same)[0] is False
    ok, why = pk_gate(pk_better | {"lora_ssim": 0.70}, dc_same)
    assert not ok and "SSIM" in why[0]


# ── the app's own setup, and the saree cut ────────────────────────────────────────────────────────


def test_store_products_are_set_up_exactly_as_the_app_serves_them():
    gharara = P(name="Embroidered Kameez with Gharara", category="3 piece", tryon_category="upper")
    s = bp.serving_setup(gharara)
    assert s["slot"] == "dresses" and s["cover_legs"] and s["bottom"] == "gharara"
    assert person_keep.BOTTOM_CAPTIONS["gharara"] in s["caption"]
    tee = P(name="Graphic Tee", category="t-shirts", tryon_category="upper")
    assert bp.serving_setup(tee) | {"caption": ""} == {"slot": "upper_body", "caption": "", "cover_legs": False,
                                                       "bottom": None}
    jeans = P(name="Slim Jeans", category="jeans", tryon_category="lower")
    assert bp.serving_setup(jeans)["slot"] == "lower_body"
    assert bp.setup_for(jeans, "jeans")["slot"] == "lower_body"


def test_a_whole_suit_filed_as_a_bottom_is_trained_as_the_whole_outfit():
    suit = P(name="2 Piece Lawn Suit", category="rtw", tryon_category="lower")
    assert bp.serving_setup(suit)["slot"] == "lower_body"  # what the store's filing alone would give
    s = bp.setup_for(suit, "womens_suit")
    assert s["slot"] == "dresses" and s["cover_legs"]


def test_collected_sets_get_their_outfits_cut():
    s = bp.collected_setup("gharara", None)
    assert s["slot"] == "dresses" and s["cover_legs"] and s["bottom"] == "gharara"
    s = bp.collected_setup("saree", "Red Banarsi Saree")
    assert s["bottom"] == "saree" and "saree" in s["caption"] and s["cover_legs"]
    assert bp.collected_setup("pant_coat", None)["bottom"] == "straight"


def test_a_saree_covers_the_legs_with_its_own_straight_drape():
    assert person_keep.bottom_type("Banarsi Silk Saree") == "saree"
    assert person_keep.has_bottom("Silk Saree") and person_keep.has_bottom("chiffon sari with blouse")
    assert not person_keep.has_bottom("Ansari lawn kurta") and person_keep.bottom_type("Ansari kurta") is None
    assert person_keep._flare("saree", 1.0) < person_keep._flare("lehenga", 1.0)


# ── pictures and the collected-photo check ────────────────────────────────────────────────────────


def _photo(w, h, seed=0, colour=(200, 190, 180)):
    rng = np.random.default_rng(seed)
    a = np.full((h, w, 3), colour, np.uint8)
    blocks = Image.fromarray((rng.random((6, 4, 3)) * 255).astype(np.uint8)).resize((w // 2, h // 2), Image.NEAREST)
    a[h // 4: h // 4 + h // 2, w // 4: w // 4 + w // 2] = np.asarray(blocks)  # a different picture per seed
    return Image.fromarray(a)


def test_store_photos_are_framed_without_stretching():
    out = bp.to_frame(_photo(600, 900, colour=(10, 120, 200)))  # 2:3, padded at the sides
    assert out.size == (768, 1024)
    assert out.getpixel((5, 500)) == (10, 120, 200)  # the padding is the photo's own backdrop
    assert bp.to_frame(_photo(900, 600)).size == (768, 1024)


def test_collected_photos_are_checked(tmp_path):
    root = tmp_path / "collected"
    good = root / "gharara" / "set01"
    good.mkdir(parents=True)
    _photo(600, 900, 1).save(good / "worn.jpg")
    _photo(600, 900, 2).save(good / "garment.jpg")
    (good / "info.txt").write_text("name: Maroon Gharara Suit\n", encoding="utf-8")
    one = root / "gharara" / "set02"
    one.mkdir()
    _photo(600, 900, 3).save(one / "worn.jpg")
    _photo(200, 300, 4).save(one / "tiny.jpg")  # too small
    twin = root / "saree" / "set01"
    twin.mkdir(parents=True)
    _photo(600, 900, 1).save(twin / "a.jpg")  # the same photo as gharara/set01/worn.jpg
    _photo(600, 900, 5).save(twin / "b.jpg")
    (root / "turban").mkdir()
    rep = bp.check_collected(root)
    assert rep["outfits"]["gharara"]["sets_ok"] == 1
    probs = " ".join(rep["outfits"]["gharara"]["problems"])
    assert "too small" in probs and "needs 2+" in probs
    assert rep["outfits"]["saree"]["sets_ok"] == 0 and "the same photo as" in rep["outfits"]["saree"]["problems"][0]
    assert rep["unknown_folders"] == ["turban"]
    assert rep["sets"][0][3] == "Maroon Gharara Suit"


def test_collector_folders_dhoti_and_candidates(tmp_path):
    """The user's Openverse collector writes collected/dhoti/_candidates/ (unreviewed downloads):
    'dhoti' is the dhoti_chola outfit, and _candidates is never a set."""
    root = tmp_path / "collected"
    cand = root / "dhoti" / "_candidates"
    cand.mkdir(parents=True)
    for i in range(3):
        _photo(600, 900, 10 + i).save(cand / f"c{i}.jpg")
    s = root / "dhoti" / "set_0001"
    s.mkdir()
    _photo(600, 900, 20).save(s / "worn_full.jpg")
    _photo(600, 900, 21).save(s / "outfit_detail.jpg")
    rep = bp.check_collected(root)
    assert rep["outfits"]["dhoti_chola"]["sets_ok"] == 1 and not rep["unknown_folders"]
    assert [x[0] for x in rep["sets"]] == ["dhoti_chola"] and rep["sets"][0][1].name == "set_0001"


def test_store_products_chosen_with_caps_and_whole_products_held_out():
    def prod(i, name, cat="pret", tryon="upper", photos=3, gender="women"):
        return P(product_id=f"s:{i}", name=name, category=cat, tryon_category=tryon, gender=gender,
                 image_url=f"https://cdn/x{i}_0.jpg", image_urls=[f"https://cdn/x{i}_{j}.jpg" for j in range(photos)])

    products = ([prod(i, "Kameez with Gharara") for i in range(8)]
                + [prod(100 + i, "Graphic Tee", "t-shirts", gender="men") for i in range(400)]
                + [prod(900, "Unstitched Lawn", tryon=None), prod(901, "Kameez with Gharara", photos=1)])
    chosen = bp.select_products(products, seed=1)
    assert len(chosen["gharara"]) == 8 and sum(s == "heldout" for _, s in chosen["gharara"]) == 1
    assert len(chosen["tshirt"]) == BY_KEY["tshirt"].cap
    assert all(p.product_id not in ("s:900", "s:901") for items in chosen.values() for p, _ in items)


# ── the Kaggle preparation, with a fake GPU ───────────────────────────────────────────────────────


class FakePrep:
    """Stands in for IDM-VTON's preprocessing: keypoints from the photo's name."""

    def __init__(self, poses):
        self.poses = poses

    def keypoints(self, img):
        k = self.poses.get(img.info.get("name"))
        return None if k is None else {"pose_keypoints_2d": k.flatten().tolist()}

    def garment_alone(self, img):
        return img.info.get("name") == "flat.jpg"

    def masks(self, person, k, slot, cover_legs, bottom):
        m = Image.new("L", (768, 1024), 0)
        m.paste(255, (200, 200, 560, 900))
        return m, Image.new("RGB", (768, 1024), (40, 40, 120))

    def garment(self, img, slot):
        return img


def test_preparation_writes_training_records(tmp_path, monkeypatch):
    from services.tryon.lora import prepare_pack

    raw, data = tmp_path / "raw", tmp_path / "data"
    (raw / "g1").mkdir(parents=True)
    for i, name in enumerate(("front.jpg", "back.jpg", "flat.jpg")):
        _photo(768, 1024, i).save(raw / "g1" / name)
    opened = Image.open

    def open_named(path, *a, **k):  # the fake reads the photo's role from its name
        img = opened(path, *a, **k).convert("RGB")
        img.info["name"] = Path(path).name
        return img

    monkeypatch.setattr(prepare_pack.Image, "open", open_named)
    group = {"group": "g1", "outfit": "gharara", "source": "pk-collected", "split": "train", "pairs": 3,
             "images": ["front.jpg", "back.jpg", "flat.jpg"], "slot": "dresses", "cover_legs": True,
             "bottom": "gharara", "caption": "gharara suit"}
    prep = FakePrep({"front.jpg": _kp(), "back.jpg": _kp(front=False)})
    records, why = prepare_pack.process_group(prep, group, raw, data)
    assert len(records) == 1  # the back view is no person photo, the flat-lay is the garment
    r = records[0]
    assert r["category"] == "dresses" and r["outfit"] == "gharara" and r["garment_caption"] == "gharara suit"
    for key in ("person_image_path", "cloth_image_path", "agnostic_mask_path", "densepose_path"):
        assert (data / r[key]).exists()
    assert why["garment alone"] == 1
    from services.tryon.lora.data import REQUIRED_FIELDS
    assert all(k in r for k in REQUIRED_FIELDS)


def test_reference_pairs_are_packed_with_their_captions(tmp_path):
    src = tmp_path / "viton"
    src.mkdir()
    for suffix in (".jpg", "_cloth.jpg", "_densepose.jpg", "_mask.png"):
        _photo(768, 1024).save(src / f"00006_00{suffix}")
    _photo(768, 1024).save(src / "00008_00_mask.png")  # incomplete: left out
    manifest = tmp_path / "m.jsonl"
    manifest.write_text(json.dumps({"sample_id": "viton-hd:test:00006_00", "garment_caption": "Round Neck Tee"}) + "\n")
    out = tmp_path / "ref"
    assert bp.reference_slice(out, src, manifest) == 1
    rec = json.loads((out / "manifests" / "ref_heldout.jsonl").read_text())
    assert rec["garment_caption"] == "Round Neck Tee" and (out / "data" / rec["agnostic_mask_path"]).exists()


def test_the_notebooks_start_from_and_compare_with_the_live_adapter():
    folder = Path(bp.LORA) / "notebooks"
    train = json.loads((folder / "pk_train.ipynb").read_text(encoding="utf-8"))
    text = "".join("".join(c["source"]) for c in train["cells"])
    assert "--init-adapter {PACK}/live_adapter" in text and "--baseline-adapter {PACK}/live_adapter" in text
    assert "pk_gate" in text and "eval_ref" in text and "eval_dc" not in text
    assert "data_choice.json" in text  # the same data in every session, or the run's order breaks
    prep = json.loads((folder / "pk_prepare.ipynb").read_text(encoding="utf-8"))
    assert "prepare_pack.py" in "".join("".join(c["source"]) for c in prep["cells"])
    for name in bp.CODE_FILES + tuple(f"../{n}" for n in bp.APP_FILES):
        assert (Path(bp.LORA) / name).exists(), name
