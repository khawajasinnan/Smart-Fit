"""Prepare the Pakistani-outfit pack for training, on Kaggle's GPU (25 Nov 2026).

    python prepare_pack.py --repo /tmp/IDM-VTON --pack PACK --out /kaggle/working/pk_prepared [--max-minutes 600]

Standalone: runs in the Kaggle environment of the LoRA notebooks, with IDM-VTON's own preprocessing
(OpenPose, human parsing, DensePose; its pinned weights from Hugging Face) and the app's own mask code
(person_keep.py, hair_keep.py, top_mask.py, garment_prep.py, copied next to this file by
build_pakistani_pack.py). Every step is the one the app runs when it serves a try-on
(services/tryon/modal_app.py: TryOn._masks and TryOn._garment_input), so the model is trained on
exactly the inputs it will be given:

1. For each product (or collected set) in PACK/raw/groups.jsonl: OpenPose on each photo; a photo
   with nobody in it whose parsing shows a garment is the garment alone (flat-lay, hanger).
2. pk_outfits.choose_pairs picks (person photo, garment photo) pairs: the person full length for the
   slot and facing the camera; the garment from a photo of it alone, else cut out of another
   front-facing photo (garment_prep.extract, as the app does with a store's model photo).
3. The person photo's garment-area mask (IDM-VTON's own, the long hair kept, the old sleeves
   included for a top, the legs for an outfit with a lower piece: person_keep.leg_area with its cut)
   and its DensePose picture.
4. Manifests in data.py's format: train.jsonl (the Pakistani pairs, rare outfits repeated a little;
   the training notebook adds the DressCode replay) and pk_heldout.jsonl / ref_heldout.jsonl for the
   evaluation; plan.json
   for training; prep_report.json (what was kept and why the rest wasn't) and sheet.jpg (a contact
   sheet to look over before training).

Resumable: what is done is listed in OUT/progress.jsonl; a later session continues after it (the
notebook copies the previous output in first). Stops cleanly after --max-minutes.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pk_outfits import View, balance, choose_pairs  # noqa: E402

HF_REPO = "yisol/IDM-VTON"
HF_REVISION = "585a32e74aee241cbc0d0cc3ab21392ca58c916a"  # the weights the app runs (modal_app.py)
CKPTS = ("humanparsing/parsing_atr.onnx", "humanparsing/parsing_lip.onnx",
         "openpose/ckpts/body_pose_model.pth", "densepose/model_final_162be9.pkl")
SMALL = (384, 512)
SIZE = (768, 1024)
GRAD_ACCUM = 16
LEARNING_RATE = 5e-5  # half the first run's: fine-tuning the live adapter, not starting over
WARMUP_FRACTION = 0.07
SESSION_TRAIN_MINUTES = 640
FLAT_GARMENT_SHARE = 0.08  # a photo with nobody in it is "the garment alone" if this much of it is garment


class NoPerson(Exception):
    pass


class Prep:
    """IDM-VTON's preprocessing, set up once (as modal_app.TryOn.load)."""

    def __init__(self, repo: Path, ckpt_dir: Path) -> None:
        import torch
        from huggingface_hub import snapshot_download

        snapshot_download(HF_REPO, revision=HF_REVISION, local_dir=str(ckpt_dir),
                          allow_patterns=["humanparsing/*", "openpose/*", "densepose/*"])
        for rel in CKPTS:  # the repo's ckpt/ files are placeholders
            link = repo / "ckpt" / rel
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(ckpt_dir / rel)
        sys.path[:0] = [str(repo), str(repo / "gradio_demo")]
        import apply_net
        import garment_prep
        import hair_keep
        import person_keep
        import top_mask
        from detectron2.data.detection_utils import _apply_exif_orientation, convert_PIL_to_numpy
        from detectron2.engine.defaults import DefaultPredictor
        from preprocess.humanparsing.run_parsing import Parsing
        from preprocess.openpose.run_openpose import OpenPose
        from utils_mask import get_mask_location

        self.pk, self.hair_keep, self.top_mask, self.garment_prep = person_keep, hair_keep, top_mask, garment_prep
        self.parsing = Parsing(0)
        self.openpose = OpenPose(0)
        self.openpose.preprocessor.body_estimation.model.to("cuda:0")
        args = apply_net.create_argument_parser().parse_args((
            "show", str(repo / "configs" / "densepose_rcnn_R_50_FPN_s1x.yaml"),
            str(ckpt_dir / "densepose" / "model_final_162be9.pkl"), "dp_segm", "-v", "--opts", "MODEL.DEVICE", "cuda"))
        cfg = apply_net.ShowAction.setup_config(args.cfg, args.model, args, [])
        self.dp_predictor = DefaultPredictor(cfg)
        self.dp_context = apply_net.ShowAction.create_context(args, cfg)
        self.dp_show = apply_net.ShowAction
        self.to_bgr = lambda img: convert_PIL_to_numpy(_apply_exif_orientation(img), format="BGR")
        self.get_mask_location = get_mask_location
        self.torch = torch

    def keypoints(self, img: Image.Image) -> dict | None:
        try:
            k = self.openpose(img.resize(SMALL))
        except (IndexError, AssertionError, ValueError):
            return None
        pts = np.array(k["pose_keypoints_2d"]).reshape(-1, 2)
        return k if pts.any() else None

    def parse(self, img: Image.Image) -> np.ndarray:
        parse, _ = self.parsing(img.resize(SMALL))
        return np.array(parse)

    def garment_alone(self, img: Image.Image) -> bool:
        """Nobody in the photo, and the parsing finds a garment: a flat-lay, hanger or mannequin."""
        parse = self.parse(img)
        gp = self.garment_prep
        return not gp.has_person(parse) and float(np.isin(parse, gp.GARMENT_LABELS["dresses"]).mean()) >= FLAT_GARMENT_SHARE

    def masks(self, person: Image.Image, k: dict, slot: str, cover_legs: bool, bottom: str | None):
        """(mask 768x1024 L, DensePose 768x1024 RGB) of the person photo, as TryOn._masks."""
        small = person.resize(SMALL)
        pts = np.array(k["pose_keypoints_2d"]).reshape(-1, 2)
        if slot != "lower_body" and (not pts[2].any() or not pts[5].any()):
            raise NoPerson
        parse, _ = self.parsing(small)
        parse = Image.fromarray(self.pk.hair_spill(np.array(parse), small).astype(np.uint8))
        mask, _ = self.get_mask_location("hd" if slot == "upper_body" else "dc", slot, parse, k)
        mask = self.hair_keep.mask_without_hair(mask, parse)
        if slot == "upper_body":
            mask = self.top_mask.cover_old_sleeves(mask, parse, small)
        img_bgr = self.to_bgr(small)
        with self.torch.no_grad():
            instances = self.dp_predictor(img_bgr)["instances"]
        if len(instances) == 0:
            raise NoPerson
        vis = self.dp_show.execute_on_outputs(self.dp_context, {"image": img_bgr}, instances)
        pose = Image.fromarray(vis[:, :, ::-1]).resize(SIZE)
        if slot == "dresses" and cover_legs:
            m = np.array(mask.convert("L")) > 127
            legs = self.pk.leg_area(np.array(parse), pts, bottom)
            if legs.shape != m.shape:
                legs = np.array(Image.fromarray(legs.astype(np.uint8) * 255).resize(m.shape[::-1])) > 127
            mask = Image.fromarray(((m | legs) * 255).astype(np.uint8))
        return mask.convert("L").resize(SIZE, Image.NEAREST), pose

    def garment(self, img: Image.Image, slot: str) -> Image.Image | None:
        """The garment cut out of a model photo, as TryOn._garment_input (without the cut-out
        model's soft edge, which needs BiRefNet: the parsing's outline is used)."""
        return self.garment_prep.extract(img, self.parse(img), slot)


def process_group(prep: Prep, g: dict, raw: Path, data: Path) -> tuple[list[dict], Counter]:
    """The training records of one product / collected set, and why photos or pairs were left out."""
    why: Counter = Counter()
    imgs = {name: Image.open(raw / g["group"] / name).convert("RGB") for name in g["images"]}
    kps, views = {}, []
    for name, img in imgs.items():
        k = prep.keypoints(img)
        if k is None:
            flat = prep.garment_alone(img)
            why["no person" if not flat else "garment alone"] += 1
            views.append(View(name, None, flat=flat, garment_ok=False))
        else:
            kps[name] = k
            views.append(View(name, np.array(k["pose_keypoints_2d"]).reshape(-1, 2)))
    records: list[dict] = []
    tried: set[tuple[str, str]] = set()
    for _ in range(4):  # a garment that can't be cut out is marked and the pairs chosen again
        pairs = [p for p in choose_pairs(views, g["slot"], g["cover_legs"], g["pairs"]) if p not in tried]
        if not pairs or len(records) >= g["pairs"]:
            break
        for pname, gname in pairs:
            if len(records) >= g["pairs"]:
                break
            tried.add((pname, gname))
            gview = next(v for v in views if v.name == gname)
            cloth = imgs[gname] if gview.flat else prep.garment(imgs[gname], g["slot"])
            if cloth is None:
                gview.garment_ok = False
                why["garment not found in the photo"] += 1
                continue
            try:
                mask, pose = prep.masks(imgs[pname], kps[pname], g["slot"], g["cover_legs"], g.get("bottom"))
            except NoPerson:
                why["person not found by DensePose"] += 1
                continue
            if (np.asarray(mask) > 127).mean() < 0.03:
                why["mask too small"] += 1
                continue
            n = len(records)
            folder = data / "pk" / g["group"]
            folder.mkdir(parents=True, exist_ok=True)
            rel = {k: f"pk/{g['group']}/{n}_{k}{ext}" for k, ext in
                   (("person", ".jpg"), ("cloth", ".jpg"), ("mask", ".png"), ("pose", ".jpg"))}
            imgs[pname].save(data / rel["person"], quality=95)
            cloth.convert("RGB").resize(SIZE, Image.LANCZOS).save(data / rel["cloth"], quality=95)
            mask.save(data / rel["mask"])
            pose.save(data / rel["pose"], quality=95)
            records.append({
                "person_image_path": rel["person"], "cloth_image_path": rel["cloth"],
                "agnostic_mask_path": rel["mask"], "densepose_path": rel["pose"],
                "category": g["slot"], "source_dataset": g["source"],
                "sample_id": f"{g['source']}:{g['outfit']}:{g['group']}:{n}", "garment_caption": g["caption"],
                "outfit": g["outfit"], "split": g["split"],
            })
    if not records:
        why["no usable pair"] += 1
    return records, why


def contact_sheet(data: Path, records: list[dict], n: int = 40, seed: int = 0) -> Image.Image:
    """person | garment | mask over the person | DensePose, for a look before training."""
    pick = random.Random(seed).sample(records, min(n, len(records)))
    tw, th = 144, 192
    sheet = Image.new("RGB", (tw * 8, (th + 14) * math.ceil(len(pick) / 2)), "white")
    for i, r in enumerate(pick):
        person = Image.open(data / r["person_image_path"]).convert("RGB")
        mask = Image.open(data / r["agnostic_mask_path"]).convert("L").resize(person.size)
        shown = Image.composite(Image.new("RGB", person.size, (255, 0, 160)), person, mask.point(lambda v: v // 2))
        tiles = [person, Image.open(data / r["cloth_image_path"]), shown, Image.open(data / r["densepose_path"])]
        x0, y0 = (i % 2) * tw * 4, (i // 2) * (th + 14)
        for j, t in enumerate(tiles):
            sheet.paste(t.convert("RGB").resize((tw, th)), (x0 + j * tw, y0 + 14))
        ImageDraw.Draw(sheet).text((x0 + 2, y0 + 1), f"{r['outfit']}: {r['garment_caption'][:60]}", fill="black")
    return sheet


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="IDM-VTON checkout at the pinned commit")
    ap.add_argument("--pack", required=True, help="the pack built by build_pakistani_pack.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ckpt-dir", default="/tmp/idm-ckpt")
    ap.add_argument("--max-minutes", type=float, default=0)
    args = ap.parse_args(argv)
    started = time.time()
    pack, out = Path(args.pack), Path(args.out)
    raw, data = pack / "raw", out / "data"
    data.mkdir(parents=True, exist_ok=True)
    groups = [json.loads(line) for line in (raw / "groups.jsonl").read_text(encoding="utf-8").splitlines() if line]

    progress = out / "progress.jsonl"
    done = {}
    if progress.exists():
        for line in progress.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done[row["group"]] = row
    todo = [g for g in groups if g["group"] not in done]
    print(f"{len(groups)} products / collected sets; {len(done)} done before, {len(todo)} to do", flush=True)

    if todo:
        prep = Prep(Path(args.repo), Path(args.ckpt_dir))
        with progress.open("a", encoding="utf-8") as log:
            for i, g in enumerate(todo, 1):
                if args.max_minutes and (time.time() - started) / 60 > args.max_minutes:
                    print("Time budget reached: run the notebook again with this output attached to continue.")
                    break
                try:
                    records, why = process_group(prep, g, raw, data)
                except Exception as exc:  # noqa: BLE001 — one bad photo never stops the run
                    records, why = [], Counter({f"error: {type(exc).__name__}": 1})
                row = {"group": g["group"], "records": records, "why": dict(why)}
                log.write(json.dumps(row) + "\n")
                log.flush()
                done[g["group"]] = row
                if i % 100 == 0:
                    print(f"  {i}/{len(todo)} ({(time.time() - started) / 60:.0f} min)", flush=True)

    complete = len(done) == len(groups)
    records = [r for row in done.values() for r in row["records"]]
    train_pk = [r for r in records if r["split"] == "train"]
    held_pk = [r for r in records if r["split"] == "heldout"]
    ref_dir = pack / "ref"
    ref_held = []
    if (ref_dir / "manifests" / "ref_heldout.jsonl").exists():
        ref_held = [json.loads(x) for x in (ref_dir / "manifests" / "ref_heldout.jsonl").read_text().splitlines() if x]
        if ref_held and not (data / "ref").exists():
            shutil.copytree(ref_dir / "data" / "ref", data / "ref")
    train = balance(train_pk)
    random.Random(25).shuffle(train)
    (out / "manifests").mkdir(exist_ok=True)
    for name, rows in (("train.jsonl", train), ("pk_heldout.jsonl", held_pk), ("ref_heldout.jsonl", ref_held)):
        (out / "manifests" / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    by_outfit: dict[str, dict] = {}
    for row in done.values():
        g = next(x for x in groups if x["group"] == row["group"])
        e = by_outfit.setdefault(g["outfit"], {"groups": 0, "train_pairs": 0, "heldout_pairs": 0, "left_out": Counter()})
        e["groups"] += 1
        e["train_pairs"] += sum(r["split"] == "train" for r in row["records"])
        e["heldout_pairs"] += sum(r["split"] == "heldout" for r in row["records"])
        e["left_out"].update(row["why"])
    report = {"complete": complete, "groups_done": len(done), "groups": len(groups),
              "by_outfit": {k: v | {"left_out": dict(v["left_out"])} for k, v in sorted(by_outfit.items())}}
    (out / "prep_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    max_steps = max(1, math.ceil(len(train) / GRAD_ACCUM))
    plan = {
        "complete": complete,
        "train_samples": len(train), "pk_train_pairs": len(train_pk),
        "pk_heldout": len(held_pk), "ref_heldout": len(ref_held),
        "passes": 1.0, "max_steps": max_steps, "grad_accum": GRAD_ACCUM,
        "warmup_steps": max(1, round(max_steps * WARMUP_FRACTION)), "learning_rate": LEARNING_RATE,
        "save_every": 25, "log_every": 5, "augment": "repo", "session_train_minutes": SESSION_TRAIN_MINUTES,
        "init_adapter": "live_adapter (dresscode-v1)",
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    if complete and train_pk:
        contact_sheet(data, train_pk).save(out / "sheet.jpg", quality=88)
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
