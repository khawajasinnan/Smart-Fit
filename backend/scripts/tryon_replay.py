"""Lay a saved try-on again on this PC, without the GPU (22 Nov 2026).

A test run from a PC (`modal run backend/services/tryon/modal_app.py::smoke ... --out X.jpg`) also
saves `X_replay.npz` in the Volume: the photo, the clean background, and for every pass what the
model was given and what it drew. Fetch it with `modal volume get smartfit-tryon-weights
debug/X_replay.npz .` and run:

    .venv-cpu\\Scripts\\python scripts\\tryon_replay.py X_replay.npz out.jpg [--telea] [--check]

The laying-in (services/tryon/person_keep.lay_layer) runs here exactly as on the GPU, so a change to
how the garment is laid into the photo can be seen in seconds instead of a GPU run. The model's
drawing itself (and the Real-ESRGAN sharpening) is taken from the file. --check: compare with the
picture the GPU made (the same code must give the same picture). --telea: rebuild the background
with Telea instead of using the file's (LaMa) one.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.tryon import person_keep as pk  # noqa: E402


def load(path: str) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as d:
        return {k: d[k] for k in d.files}


def _img(a: np.ndarray) -> Image.Image:
    return Image.fromarray(np.asarray(a, dtype=np.uint8))


def _box(d: dict, key: str) -> tuple[int, int, int, int] | None:
    v = d.get(key)
    return tuple(int(x) for x in v) if v is not None and v.size == 4 else None


def matte_of(img: Image.Image, model: str) -> np.ndarray:
    """The person cut-out (BiRefNet ONNX, the file modal_app.py uses) on this PC's CPU (~10 s)."""
    import onnxruntime as ort  # not a backend dependency: pip install onnxruntime (any folder on PYTHONPATH)

    s = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    return pk.matte_output(s.run(None, {s.get_inputs()[0].name: pk.matte_input(img)})[0])


def _long(d: dict, category: str) -> bool:
    """A top worn long (person_keep.long_top), from the caption the file saved (files before 1 Dec 2026
    have none: not long)."""
    return pk.long_top(str(d["caption"]), category) if "caption" in d else False


def layer(d: dict, i: int, canvas: Image.Image, plate: Image.Image, matte_model: str | None = None,
          resharpen: bool = False, off: tuple[str, ...] = ()):
    p = f"l{i}_"
    sharp = _img(d[p + "sharp"])
    if resharpen:  # a file made before 25 Nov 2026: its Real-ESRGAN picture finished the new way
        soft = _img(d[p + "out"]).resize(sharp.size, Image.LANCZOS)
        sharp = pk.finish_upscale(soft, pk.esr_from(sharp, soft))
    keep = pk.fill_holes(d[p + "keep"])  # as keep_mask does now (older files lack it)
    if pk.fix_on("keep_face_cover", off) and d.get(p + "kp") is not None:  # as keep_mask does since 1 Dec 2026
        keep = keep | pk.face_cover(d[p + "orig_parse"], d[p + "kp"])
    if pk.fix_on("main_person_only", off):  # as modal_app._layer: never another person in the photo
        mine = pk.main_person(d[p + "orig_parse"])
        if mine is not None:
            d = {**d, p + "paint": d[p + "paint"] & mine}
    matte = d[p + "matte"].astype(np.float32) / 255 if p + "matte" in d else None
    out = _img(d[p + "out"])
    category = str(d.get("category", "")) if i == 1 else "upper_body"
    report: set[str] = set()
    out, changed = pk.fix_generated(out, _img(d[p + "work"]), d[p + "gen_parse"], d[p + "orig_parse"],
                                    d[p + "paint"], category, _img(d[p + "garment"]), report=report,
                                    keypoints=d.get(p + "kp"), long_garment=_long(d, category), off=off)
    if (matte is None or changed) and matte_model:
        matte = matte_of(out, matte_model)
    if changed:  # the saved 2x picture is of the uncorrected drawing: enlarge the corrected one
        sharp = out.resize(sharp.size, Image.LANCZOS)
    body = d.get(p + "body")  # DensePose's body (files from 24 Nov 2026 on)
    body = body if body is not None and body.shape == d[p + "gen_parse"].shape else None
    fake = pk.invented_limbs(d[p + "gen_parse"], d[p + "orig_parse"], d[p + "paint"] & ~keep, body)
    if (category == "upper_body" and pk.fix_on("trousers_below_top", off) and d.get(p + "kp") is not None
            and not _long(d, category)):
        fake = fake | pk.trouser_band(d[p + "gen_parse"], d[p + "orig_parse"], d[p + "paint"] & ~keep, d[p + "kp"])[1]
    if i == 1:
        kp = d.get(p + "kp")
        notes = pk.accuracy_notes(d[p + "orig_parse"], d[p + "gen_parse"], d[p + "paint"] & ~keep,
                                  kp if kp is not None and kp.size else None, body, category,
                                  bool(d["cover_legs"]) if "cover_legs" in d else False)
        print("notes:", notes + sorted(report | ({"limbs_trimmed"} if fake.any() else set())))
    return pk.lay_layer(canvas, plate, _box(d, p + "box"), _img(d[p + "work"]), out,
                        _img(d[p + "garment"]), d[p + "gen_parse"], d[p + "orig_parse"], keep,
                        d[p + "paint"] & ~keep, lambda _img_: sharp, matte=matte, fake=fake, off=off)


def replay(d: dict, plate: Image.Image | None = None, matte_model: str | None = None,
           resharpen: bool = False, off: tuple[str, ...] = ()) -> Image.Image:
    full = _img(d["full"])
    plate = plate if plate is not None else _img(d["plate"])
    pic, gen, _, alpha, base = layer(d, 1, full, plate, matte_model, resharpen, off)
    if "l2_out" not in d:
        return pic
    keep1 = pk.fill_holes(d["l1_keep"])
    if _box(d, "l1_box") is not None:  # a zoomed first pass, in the whole picture's frame (25 Nov 2026)
        gen, keep1, alpha = pk.to_whole(gen, keep1, alpha, _box(d, "l1_box"), full.size)
    # as modal_app.generate: the first top goes back to the background only where pass 2 paints
    hold2 = 1 - pk.place(d["l2_paint"], _box(d, "dpx"), full.size)
    takeback = pk.top_alpha(gen, keep1, alpha, hold2)
    canvas2 = Image.composite(plate, pic, takeback)
    pic2, _, _, alpha2, _ = layer(d, 2, canvas2, plate, matte_model, resharpen, off)
    matte2 = d["l2_matte"].astype(np.float32) / 255 if "l2_matte" in d else None
    return pk.merge_detail(pic, pic2, canvas2, alpha2, _box(d, "dpx"), matte2)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("replay")
    ap.add_argument("out")
    ap.add_argument("--telea", action="store_true", help="rebuild the background with Telea")
    ap.add_argument("--check", action="store_true", help="compare with the GPU's own picture")
    ap.add_argument("--resharpen", action="store_true",
                    help="a file from before 25 Nov 2026: finish its 2x garment the new, sharper way")
    ap.add_argument("--matte", help="BiRefNet .onnx: cut the person out here when the file has no cut-out")
    ap.add_argument("--off", action="append", default=[], choices=sorted(pk.FIXES),
                    help="switch one of the 1 Dec 2026 fixes off (A/B), repeatable")
    a = ap.parse_args()
    d = load(a.replay)
    plate = pk.clean_plate(_img(d["full"]), pk.plate_person(d["parse_full"])) if a.telea else None
    pic = replay(d, plate, a.matte, a.resharpen, tuple(a.off))
    pic.save(a.out, quality=92)
    if a.check:
        last = max(int(k[1]) for k in d if k.startswith("l") and k.endswith("_picture"))
        gpu = np.asarray(d[f"l{last}_picture"], dtype=np.int16)
        diff = np.abs(np.asarray(pic, dtype=np.int16) - gpu)
        print(f"vs GPU picture: max diff {diff.max()}, mean {diff.mean():.3f}")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
