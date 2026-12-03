"""Run a set of try-ons on the deployed GPU app and save before/after sheets (23 Nov 2026).

    PYTHONPATH=data/pylib .venv-cpu\\Scripts\\python scripts\\tryon_eval.py plan.json OUT_DIR [--only name,name]

plan.json: [{"name": "m01_kameez", "person": "path", "garment": "path", "category": "dress",
             "garment_name": "White Plain Kameez Shalwar"}, ...]
category: "upper" | "lower" | "dress" (the catalog's slot; an Eastern outfit filed as a top whose
photo is a model photo is given as "dress", as the service does). Each pair is framed and
captioned exactly as services/tryon/main.py does, sent to the deployed `smartfit-tryon` app (each
pair = one GPU run), and its result, replay file (scripts/tryon_replay.py) and a before/after sheet
are saved in OUT_DIR. People's photos are private: OUT_DIR must be under datasets/ (gitignored).
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.tryon import imaging, person_keep  # noqa: E402

IDM = {"upper": "upper_body", "lower": "lower_body", "dress": "dresses"}


def _open(path: str) -> Image.Image:
    try:
        import pillow_heif  # iPhone photos

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def inputs(item: dict) -> dict:
    person = _open(item["person"])
    garment = _open(item["garment"])
    return {
        "person_jpeg": imaging.to_jpeg(imaging.frame_person(person)),
        "person_full_jpeg": imaging.to_jpeg(imaging.frame_person(person, imaging.full_size(person)), quality=94),
        "garment_jpeg": imaging.to_jpeg(imaging.frame_garment(garment)),
        "category": IDM[item["category"]],
        "caption": imaging.garment_caption(item.get("garment_name") or "", item["category"]),
        "cover_legs": item["category"] == "dress" and person_keep.has_bottom(item.get("garment_name") or ""),
        # as main.py: the lower piece's cut in the caption (24 Nov 2026)
        **({"caption": person_keep.bottom_caption(
            imaging.garment_caption(item.get("garment_name") or "", item["category"]),
            person_keep.bottom_type(item.get("garment_name") or ""))}
           if item["category"] == "dress" and person_keep.has_bottom(item.get("garment_name") or "") else {}),
        "before": imaging.frame_person(person, (768, 1024)),
        "garment_img": garment,
    } | _sleeve(item, garment)


def _sleeve(item: dict, garment: Image.Image) -> dict:
    """The sleeve length in the caption, as the app adds it (2 Dec 2026: without it, test runs drew long
    sleeves the app wouldn't): the plan's "sleeve", else the name, else the recommendation service's
    FashionCLIP check of the garment photo (localhost:8002, when running)."""
    if item["category"] not in ("upper", "dress"):
        return {}
    base = imaging.garment_caption(item.get("garment_name") or "", item["category"])
    if item["category"] == "dress" and person_keep.has_bottom(item.get("garment_name") or ""):
        base = person_keep.bottom_caption(base, person_keep.bottom_type(item.get("garment_name") or ""))
    sleeve = item.get("sleeve") or imaging.sleeve_from_name(item.get("garment_name") or "")
    if sleeve:
        return {"caption": imaging.canonical_sleeve(base, sleeve)}
    if "sleeve" in base.lower():
        return {}
    try:
        import base64

        import httpx

        res = httpx.post("http://127.0.0.1:8002/garment/check", timeout=30.0, json={
            "image_base64": base64.b64encode(imaging.to_jpeg(imaging.frame_garment(garment))).decode()})
        found = res.json().get("sleeve") if res.status_code == 200 else None
    except Exception:  # noqa: BLE001 - no service: no sleeve words, as the app without it
        found = None
    return {"caption": imaging.with_sleeve(base, found)} if found in ("long sleeve", "short sleeve", "sleeveless") else {}


def sheet(before: Image.Image, garment: Image.Image, after: Image.Image, title: str) -> Image.Image:
    h = 900
    tiles = [im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in (garment, before, after)]
    out = Image.new("RGB", (sum(t.width for t in tiles) + 16, h + 22), "white")
    x = 0
    for t in tiles:
        out.paste(t, (x, 22))
        x += t.width + 8
    ImageDraw.Draw(out).text((4, 4), title, fill="black")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("plan")
    ap.add_argument("out")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--app", default="smartfit-tryon", help="the deployed app (smartfit-tryon-test: a change on trial)")
    ap.add_argument("--steps", type=int, default=30, help="drawing steps per pass (the service's tryon_steps)")
    ap.add_argument("--fetch-only", action="store_true", help="no GPU: download results already made, redo the sheets")
    a = ap.parse_args()
    import modal

    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    if a.only:
        wanted = set(a.only.split(","))
        plan = [p for p in plan if p["name"] in wanted]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tryon = modal.Cls.from_name(a.app, "TryOn")()
    vol = modal.Volume.from_name("smartfit-tryon-weights")

    def fetch(path: str) -> bytes:
        for attempt in range(6):  # a network blip must not cost a GPU run
            try:
                return b"".join(vol.read_file(path))
            except Exception:  # noqa: BLE001
                if attempt == 5:
                    raise
                time.sleep(5 * (attempt + 1))
        return b""

    def run(item: dict) -> dict:
        x = inputs(item)
        t0 = time.time()
        made = False
        try:  # already made (a network drop stopped an earlier batch): download it, no second GPU run
            next(iter(vol.read_file(f"debug/eval_{item['name']}.jpg")))
            made = True
        except Exception:  # noqa: BLE001
            pass
        if a.fetch_only or made:
            res = {"ok": True, "reused": True}
        else:
            res = tryon.generate.remote(x["person_jpeg"], x["garment_jpeg"], x["category"], x["caption"],
                                        steps=a.steps, person_full_jpeg=x["person_full_jpeg"],
                                        save_as=f"eval_{item['name']}",
                                        cover_legs=x["cover_legs"])
        info = {k: res.get(k) for k in ("ok", "error_code", "message", "kept", "zoom", "detail", "garment_cut",
                                        "caption", "size", "seconds", "reused", "notes")} | {"name": item["name"], "wall_s": round(time.time() - t0)}
        if res.get("ok"):
            for suffix in (".jpg", "_replay.npz"):
                data = fetch(f"debug/eval_{item['name']}{suffix}")
                (out / f"{item['name']}{suffix}").write_bytes(data)
            after = Image.open(io.BytesIO((out / f"{item['name']}.jpg").read_bytes())).convert("RGB")
            sheet(x["before"], x["garment_img"], after, f"{item['name']} | {x['category']} | {x['caption']}").save(
                out / f"{item['name']}_sheet.jpg", quality=88)
        print(json.dumps(info), flush=True)
        return info

    def safe(item: dict) -> dict:
        try:
            return run(item)
        except Exception as exc:  # noqa: BLE001 - one failure must not stop the others
            info = {"ok": False, "name": item["name"], "error": f"{type(exc).__name__}: {exc}"[:200]}
            print(json.dumps(info), flush=True)
            return info

    with ThreadPoolExecutor(a.workers) as pool:
        results = list(pool.map(safe, plan))
    log = out / "results.jsonl"
    with log.open("a", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r) + "\n")
    gpu = sum(1 for r in results if r.get("ok") and not r.get("reused"))
    print(f"{sum(1 for r in results if r.get('ok'))}/{len(results)} made; {gpu} new GPU runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
