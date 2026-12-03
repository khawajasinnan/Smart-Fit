"""Build the Kaggle pack for the Pakistani-outfit retraining (25 Nov 2026).

    python services/tryon/lora/build_pakistani_pack.py --check-collected D:/Smart-Fit/datasets/pk-tryon/collected
    python services/tryon/lora/build_pakistani_pack.py OUT_DIR [--collected DIR] [--live-adapter DIR]
                                                       [--max-images 4] [--limit-per-outfit N] [--zip] [--dry-run]

Runs on this PC (backend/.venv-cpu). The user's decisions: store product photos are used for
training for academic use only, kept private (a PRIVATE Kaggle dataset, never committed) and deleted
after; the rare outfits come from photos the user collects; preparation and training run on Kaggle's
free T4 x2; turbans are left out.

What goes in the pack (OUT_DIR, keep it under backend/data/, which git ignores):
- raw/<group>/<n>.jpg + raw/groups.jsonl: each store product (or collected set) of the outfits in
  pk_outfits.OUTFITS with its photos at 768x1024 (padded, never stretched), the try-on slot, caption,
  whether the legs are painted and the lower piece's cut, exactly as the app decides them when it
  serves that product (services/tryon/main.py), and whether it is held out for the evaluation.
- ref/: VITON-HD test pairs for the "not worse" check (the training notebook adds DressCode pairs,
  replayed during training and checked after it, when the earlier DressCode pack is attached).
- live_adapter/: the adapter the app runs today (dresscode-v1), checked against its pinned SHA-256:
  training starts from it, and the evaluation compares against it.
- code/: the training, evaluation and preparation code (prepare_pack.py runs the masks, DensePose and
  garment cut-outs on Kaggle's GPU: the same steps as the app's own).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import random
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

LORA = Path(__file__).resolve().parent
BACKEND = LORA.parents[2]
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from services.tryon.lora.pk_outfits import BY_KEY, OUTFITS, classify, dhash, heldout_count, near_duplicates  # noqa: E402

WIDTH, HEIGHT = 768, 1024
CODE_FILES = (
    "data.py", "idm.py", "lora_config.py", "train_lora.py", "eval_lora.py", "requirements-lora.txt",
    "pk_outfits.py", "prepare_pack.py", "requirements-prep.txt",
)
APP_FILES = ("person_keep.py", "hair_keep.py", "top_mask.py", "garment_prep.py")  # the app's own mask code
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
MIN_SHORT, MIN_LONG = 480, 640  # pixels: smaller photos are too soft to learn embroidery from
COLLECT_TARGET = 100  # sets per rare outfit the user aims for
CONCURRENCY = 4  # store photos downloaded at once (polite)
PAUSE = 0.25  # seconds between one worker's downloads


# ── what the app does with a product (training must match serving) ────────────────────────────────
def serving_setup(product, whole: bool = False) -> dict:
    """slot, caption, cover_legs and bottom for a store product, as services/tryon/main.py serves it
    when its photo shows a model (training photos always do). `whole`: the full outfit, whatever the
    store filed it as (setup_for)."""
    from services.tryon import imaging, person_keep
    from services.tryon.main import IDM_CATEGORY, full_look

    text = f"{product.name} {product.category or ''}"
    category = "dress" if whole or full_look(product, True) else (product.tryon_category or "upper")
    caption = imaging.garment_caption(product.name, product.category)
    named = imaging.sleeve_from_name(product.name) if category in ("upper", "dress") else None
    if named:
        caption = imaging.canonical_sleeve(caption, named)
    cover_legs = category == "dress" and person_keep.has_bottom(text)
    bottom = person_keep.bottom_type(text) if cover_legs else None
    if cover_legs:
        caption = person_keep.bottom_caption(caption, bottom)
    return {"slot": IDM_CATEGORY[category], "caption": caption, "cover_legs": cover_legs, "bottom": bottom}


def setup_for(product, outfit_key: str) -> dict:
    """serving_setup, except that a whole look a store filed as a bottom (25 Nov 2026: "2 Piece Lawn
    Suit", "Sherwani and Dhoti" filed as "lower") is trained as the full outfit it is: the model must
    not learn to paint a suit's top half from the legs' mask."""
    setup = serving_setup(product)
    if BY_KEY[outfit_key].slot == "dresses" and setup["slot"] == "lower_body":
        setup = serving_setup(product, whole=True)
    return setup


def collected_setup(outfit_key: str, name: str | None) -> dict:
    """The same for a set of photos the user collected: the outfit's own slot and cut, and the
    set's name (info.txt) as the caption when there is one."""
    from services.tryon import imaging, person_keep

    o = BY_KEY[outfit_key]
    caption = imaging.garment_caption(name, None) if name else o.caption
    text = f"{name or ''} {o.caption}"
    bottom = person_keep.bottom_type(name or "") or o.bottom
    cover_legs = o.slot == "dresses" and (bottom is not None or person_keep.has_bottom(text))
    if cover_legs:
        caption = person_keep.bottom_caption(caption, bottom)
    return {"slot": o.slot, "caption": caption, "cover_legs": cover_legs, "bottom": bottom}


# ── pictures ─────────────────────────────────────────────────────────────────────────────────────
def to_frame(img: Image.Image) -> Image.Image:
    """768x1024 (IDM-VTON's 3:4) without stretching: padded on the short side with the photo's own
    border colour (the median of its outer pixels), so the backdrop looks continuous."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    a = np.asarray(img)
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    fill = tuple(int(v) for v in np.median(border, axis=0))
    target = WIDTH / HEIGHT
    if w / h > target:  # too wide: pad above and below
        nw, nh = w, round(w / target)
    else:  # too tall (store photos are often 2:3): pad left and right
        nw, nh = round(h * target), h
    canvas = Image.new("RGB", (nw, nh), fill)
    canvas.paste(img, ((nw - w) // 2, (nh - h) // 2))
    return canvas.resize((WIDTH, HEIGHT), Image.LANCZOS)


def photo_problem(img: Image.Image) -> str | None:
    w, h = img.size
    if min(w, h) < MIN_SHORT or max(w, h) < MIN_LONG:
        return f"too small ({w}x{h}; at least {MIN_SHORT} px on the short side and {MIN_LONG} on the long side)"
    return None


def group_id(source: str, outfit: str, ident: str) -> str:
    """A folder name that says nothing about the shopper or the store's URL."""
    return f"{source}-{outfit}-{hashlib.sha256(ident.encode()).hexdigest()[:10]}"


# ── the user's collected photos ──────────────────────────────────────────────────────────────────
def _read_name(folder: Path) -> str | None:
    info = folder / "info.txt"
    if not info.exists():
        return None
    for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*name\s*:\s*(.+)", line, re.I)
        if m:
            return m.group(1).strip()[:120]
    return None


FOLDER_ALIASES = {"dhoti": "dhoti_chola", "chola": "dhoti_chola", "gilgit": "gilgiti", "baloch": "balochi"}


def check_collected(root: Path) -> dict:
    """Checks the user's folders: <root>/<outfit key>/<set>/ with 2+ photos of the SAME outfit (a
    full-length photo of someone wearing it, plus a photo of the outfit alone or a second worn photo).
    Returns {"outfits": {key: {"sets_ok", "target", "problems": [...]}}, "unknown_folders": [...],
    "sets": [(key, set folder, [photo paths], name)]}."""
    report: dict = {"outfits": {}, "unknown_folders": [], "sets": []}
    seen: dict[int, str] = {}
    if not root.exists():
        return report
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        key = FOLDER_ALIASES.get(folder.name, folder.name)
        if key not in BY_KEY:
            report["unknown_folders"].append(folder.name)
            continue
        entry = report["outfits"].setdefault(key, {"sets_ok": 0, "target": COLLECT_TARGET, "problems": []})
        # "_candidates" etc.: unreviewed downloads (the Openverse collector), never a set
        for s in sorted(p for p in folder.iterdir() if p.is_dir() and not p.name.startswith("_")):
            photos = sorted(p for p in s.iterdir() if p.suffix.lower() in PHOTO_TYPES)
            good, hashes = [], []
            for p in photos:
                try:
                    with Image.open(p) as im:
                        im = ImageOps.exif_transpose(im)
                        bad = photo_problem(im)
                        h = dhash(np.asarray(im.convert("L")))
                except OSError:
                    entry["problems"].append(f"{s.name}/{p.name}: can't be opened")
                    continue
                if bad:
                    entry["problems"].append(f"{s.name}/{p.name}: {bad}")
                    continue
                twin = next((name for k, name in seen.items() if bin(k ^ h).count("1") <= 4), None)
                if twin and not twin.startswith(f"{folder.name}/{s.name}/"):
                    entry["problems"].append(f"{s.name}/{p.name}: the same photo as {twin}")
                    continue
                seen[h] = f"{folder.name}/{s.name}/{p.name}"
                good.append(p)
                hashes.append(h)
            dupes = near_duplicates(hashes)
            if dupes:
                entry["problems"].append(f"{s.name}: {len(dupes)} photo(s) repeat another in the set (left out)")
            good = [p for i, p in enumerate(good) if i not in dupes]
            if len(good) < 2:
                entry["problems"].append(f"{s.name}: needs 2+ different good photos of the same outfit (has {len(good)})")
                continue
            entry["sets_ok"] += 1
            report["sets"].append((key, s, good, _read_name(s)))
    return report


def print_check(report: dict) -> None:
    print("Collected photos:")
    for o in OUTFITS:
        e = report["outfits"].get(o.key)
        if e is None:
            if o.collect:
                print(f"  {o.label:34s} no folder yet ({o.key}/)")
            continue
        print(f"  {o.label:34s} {e['sets_ok']:4d} usable sets (aim: {e['target']}+)")
        for p in e["problems"][:12]:
            print(f"      - {p}")
        if len(e["problems"]) > 12:
            print(f"      ... and {len(e['problems']) - 12} more")
    if report["unknown_folders"]:
        names = ", ".join(o.key for o in OUTFITS)
        print(f"  Folders with unknown names (left out): {report['unknown_folders']}. Use one of: {names}")


# ── store products ───────────────────────────────────────────────────────────────────────────────
def select_products(products, seed: int) -> dict[str, list[tuple[object, str]]]:
    """Per outfit, up to its cap of store products with 2+ photos (seeded), each marked "train" or
    "heldout" (whole products are held out, never one photo of a product used in training)."""
    rng = random.Random(seed)
    by: dict[str, list] = {}
    for p in products:
        if p.tryon_category is None or len(set([p.image_url, *p.image_urls])) < 2:
            continue
        key = classify(p.name, p.category, p.gender)
        if key:
            by.setdefault(key, []).append(p)
    out: dict[str, list[tuple[object, str]]] = {}
    for key, items in by.items():
        items = sorted(items, key=lambda p: p.product_id)
        rng.shuffle(items)
        items = items[: BY_KEY[key].cap]
        n_held = heldout_count(len(items))
        out[key] = [(p, "heldout" if i < n_held else "train") for i, p in enumerate(items)]
    return out


def _photo_urls(product, limit: int) -> list[str]:
    urls = [product.image_url] + [u for u in product.image_urls if u != product.image_url]
    return [u for u in dict.fromkeys(urls) if u.startswith("https://")][:limit]


async def _download_all(jobs: list[tuple[str, list[str]]], out_raw: Path) -> dict[str, list[str]]:
    """{group: [saved file names]}; each photo framed to 768x1024 and near-duplicates dropped.
    Stops (keeps what it has) if the stores start refusing (HTTP 429) instead of pushing on."""
    import httpx

    sem = asyncio.Semaphore(CONCURRENCY)
    refused = {"n": 0}
    saved: dict[str, list[str]] = {}

    async def one(client, url: str) -> Image.Image | None:
        if refused["n"] >= 5:
            return None
        async with sem:
            await asyncio.sleep(PAUSE)
            try:
                res = await client.get(url, timeout=30.0)
            except httpx.HTTPError:
                return None
        if res.status_code == 429:
            refused["n"] += 1
            return None
        if res.status_code != 200 or len(res.content) > 15_000_000:
            return None
        try:
            with Image.open(io.BytesIO(res.content)) as im:
                im.load()
                return None if photo_problem(im) else to_frame(im)
        except OSError:
            return None

    headers = {"User-Agent": "SmartFit-research/1.0 (academic project; private training set)"}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        for n, (gid, urls) in enumerate(jobs, 1):
            imgs = [im for im in await asyncio.gather(*(one(client, u) for u in urls)) if im is not None]
            drop = near_duplicates([dhash(np.asarray(im.convert("L"))) for im in imgs])
            imgs = [im for i, im in enumerate(imgs) if i not in drop]
            if len(imgs) >= 2:
                folder = out_raw / gid
                folder.mkdir(parents=True, exist_ok=True)
                names = []
                for i, im in enumerate(imgs):
                    im.save(folder / f"{i}.jpg", quality=92)
                    names.append(f"{i}.jpg")
                saved[gid] = names
            if n % 100 == 0:
                print(f"  {n}/{len(jobs)} products downloaded", flush=True)
            if refused["n"] >= 5:
                print("The stores are refusing downloads (HTTP 429): stopped politely with what we have.")
                break
    return saved


# ── the "not worse" reference pairs ──────────────────────────────────────────────────────────────
def reference_slice(out: Path, folder: Path, manifest: Path) -> int:
    """The local VITON-HD test pairs (<id>.jpg, <id>_cloth.jpg, <id>_mask.png, <id>_densepose.jpg) into
    out/data/ref/vitonhd/ and out/manifests/ref_heldout.jsonl: the live adapter's own kind of data, to
    check the new adapter is not worse there. (The training notebook adds DressCode pairs too when the
    earlier DressCode pack is attached on Kaggle: the DressCode set is no longer on this PC.)"""
    captions = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                captions[r["sample_id"].rsplit(":", 1)[-1]] = r.get("garment_caption")
    dest = out / "data" / "ref" / "vitonhd"
    records = []
    for mask in sorted(folder.glob("*_mask.png")) if folder.exists() else []:
        sid = mask.name[: -len("_mask.png")]
        files = {"person_image_path": f"{sid}.jpg", "cloth_image_path": f"{sid}_cloth.jpg",
                 "agnostic_mask_path": f"{sid}_mask.png", "densepose_path": f"{sid}_densepose.jpg"}
        if not all((folder / f).exists() for f in files.values()):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        for f in files.values():
            shutil.copy2(folder / f, dest / f)
        records.append({k: f"ref/vitonhd/{f}" for k, f in files.items()} | {
            "category": "upper_body", "source_dataset": "viton-hd", "sample_id": f"viton-hd:test:{sid}",
            "garment_caption": captions.get(sid) or "top"})
    (out / "manifests").mkdir(parents=True, exist_ok=True)
    (out / "manifests" / "ref_heldout.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records),
                                                          encoding="utf-8")
    return len(records)


def pinned_lora_sha() -> str:
    text = (BACKEND / "services" / "tryon" / "modal_app.py").read_text(encoding="utf-8")
    return re.search(r'LORA_SHA256 = "([0-9a-f]{64})"', text).group(1)


def copy_live_adapter(src: Path, dest: Path) -> str:
    weights = src / "adapter_model.safetensors"
    if not weights.exists() or not (src / "adapter_config.json").exists():
        sys.exit(f"{src} must hold adapter_model.safetensors and adapter_config.json")
    sha = hashlib.sha256(weights.read_bytes()).hexdigest()
    if sha != pinned_lora_sha():
        sys.exit(f"{weights} is not the live adapter (SHA-256 {sha[:12]}..., the app pins {pinned_lora_sha()[:12]}...)")
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("adapter_model.safetensors", "adapter_config.json"):
        shutil.copy2(src / name, dest / name)
    return sha


# ── main ─────────────────────────────────────────────────────────────────────────────────────────
async def _load_catalog():
    import httpx

    from shared import catalog_store

    async with httpx.AsyncClient(timeout=120) as client:
        return await catalog_store.load_products(client)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", nargs="?")
    ap.add_argument("--check-collected", metavar="DIR", help="only check the collected photos and print a report")
    ap.add_argument("--collected", default=str(REPO / "datasets" / "pk-tryon" / "collected"))
    ap.add_argument("--live-adapter", default=str(BACKEND / "data" / "lora" / "dresscode-v1"))
    ap.add_argument("--reference-dir", default=str(REPO / "datasets" / "viton-hd test split"))
    ap.add_argument("--max-images", type=int, default=4, help="photos per store product at most")
    ap.add_argument("--limit-per-outfit", type=int, default=0, help="a small trial pack: this many products per outfit")
    ap.add_argument("--seed", type=int, default=25)
    ap.add_argument("--dry-run", action="store_true", help="only count what would go in (nothing downloaded)")
    ap.add_argument("--zip", action="store_true")
    args = ap.parse_args()

    if args.check_collected:
        print_check(check_collected(Path(args.check_collected)))
        return 0
    if not args.out:
        ap.error("OUT_DIR is needed (or --check-collected DIR)")
    out = Path(args.out)
    if out.exists() and any(out.iterdir()) and not args.dry_run:
        sys.exit(f"{out} is not empty; choose a new folder.")

    collected = check_collected(Path(args.collected))
    print_check(collected)
    products = asyncio.run(_load_catalog())
    import logging

    for noisy in ("httpx", "httpcore", "PIL"):  # the app's logging setup turns these up to DEBUG
        logging.getLogger(noisy).setLevel(logging.WARNING)
    chosen = select_products(products, args.seed)
    if args.limit_per_outfit:
        chosen = {k: v[: args.limit_per_outfit] for k, v in chosen.items()}
    print("\nStore products chosen (train + held out):")
    for o in OUTFITS:
        items = chosen.get(o.key, [])
        held = sum(s == "heldout" for _, s in items)
        sets = collected["outfits"].get(o.key, {}).get("sets_ok", 0)
        print(f"  {o.label:34s} {len(items):5d} products ({held} held out)   + {sets} collected sets")
    if args.dry_run:
        return 0

    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    groups: list[dict] = []
    jobs = []
    for key, items in chosen.items():
        for p, split in items:
            gid = group_id("store", key, p.product_id)
            jobs.append((gid, _photo_urls(p, args.max_images)))
            groups.append({"group": gid, "outfit": key, "source": "pk-catalog", "split": split,
                           "pairs": BY_KEY[key].pairs if split == "train" else 1} | setup_for(p, key))
    print(f"\nDownloading photos of {len(jobs)} products ({CONCURRENCY} at a time)...", flush=True)
    saved = asyncio.run(_download_all(jobs, raw))
    groups = [g | {"images": saved[g["group"]]} for g in groups if g["group"] in saved]

    rng = random.Random(args.seed)
    by_outfit: dict[str, list] = {}
    for key, s, photos, name in collected["sets"]:
        by_outfit.setdefault(key, []).append((s, photos, name))
    for key, sets in by_outfit.items():
        rng.shuffle(sets)
        n_held = heldout_count(len(sets))
        for i, (s, photos, name) in enumerate(sets):
            gid = group_id("own", key, f"{s.parent.name}/{s.name}")
            (raw / gid).mkdir(parents=True, exist_ok=True)
            names = []
            for j, p in enumerate(photos):
                with Image.open(p) as im:
                    to_frame(im).save(raw / gid / f"{j}.jpg", quality=92)
                names.append(f"{j}.jpg")
            split = "heldout" if i < n_held else "train"
            groups.append({"group": gid, "outfit": key, "source": "pk-collected", "split": split,
                           "pairs": BY_KEY[key].pairs if split == "train" else 1, "images": names}
                          | collected_setup(key, name))
    (raw / "groups.jsonl").write_text("".join(json.dumps(g) + "\n" for g in groups), encoding="utf-8")

    n_ref = reference_slice(out / "ref", Path(args.reference_dir), REPO / "datasets" / "manifests" / "vitonhd_test.jsonl")
    sha = copy_live_adapter(Path(args.live_adapter), out / "live_adapter")

    (out / "code").mkdir()
    for name in CODE_FILES:
        shutil.copy2(LORA / name, out / "code" / name)
    for name in APP_FILES:
        shutil.copy2(LORA.parent / name, out / "code" / name)
    count = Counter((g["outfit"], g["split"]) for g in groups)
    plan = {
        "dataset": "pakistani outfits (store photos + collected)",
        "groups": {o.key: {"train": count[(o.key, "train")], "heldout": count[(o.key, "heldout")]} for o in OUTFITS},
        "photos": sum(len(g["images"]) for g in groups),
        "reference_pairs": n_ref,
        "live_adapter_sha256": sha,
        "seed": args.seed,
    }
    (out / "pack.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    (out / "README.txt").write_text(
        "SmartFit Pakistani-outfit try-on pack. Store photos are used for academic research only: keep this "
        "dataset PRIVATE on Kaggle and delete it (here and on Kaggle) when training is done. VITON-HD is "
        "licensed for non-commercial research.\n", encoding="utf-8")
    print(json.dumps(plan, indent=2))
    if args.zip:
        archive = shutil.make_archive(str(out), "zip", root_dir=out)
        print(f"zip: {archive} ({Path(archive).stat().st_size / 1e9:.2f} GB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
