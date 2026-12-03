"""Retrain kit: the try-on model learns from real shoppers' ratings (22 Nov 2026).

Shoppers rate each try-on in the app (1-5 stars and the problems they saw) and may tick "let
SmartFit learn from this try-on" (services/tryon/main.py, POST /tryon/{job}/feedback). Only then are
their photo, the garment photo and the result kept, in their own private folder. This turns those
consented examples into a LoRA training pack in the format of the DressCode pack (data.py):

    python -m services.tryon.lora.feedback_pack OUT_DIR [--min-rating 4] [--dry-run] [--no-masks]

1. Reads the consented try-on ratings (user_feedback, product 'tryon:*', photos kept).
2. Accepted results (at least --min-rating stars and no problem ticked) become TRAINING samples: the
   result is the person wearing the garment, the garment photo the cloth. Training on the outputs
   shoppers accepted is rejection-sampling fine-tuning: the model learns to give more of what real
   people judged right. Hard cases (2 stars or less, or a problem ticked) become an EVALUATION set:
   their own photo and the garment, to run the live and the new adapter on and compare (by eye: there
   is no "right" picture for them).
3. Pictures come through short-lived signed links into OUT_DIR/data/feedback/<sample>/. A sample's
   id is a hash of the try-on id: no user id, name or email goes into the pack.
4. Masks: IDM-VTON's training needs the garment-area mask and the DensePose picture of each training
   picture. The deployed try-on app makes them (modal_app.TryOn.prepare_training, one GPU container
   for the whole pack); --no-masks leaves them out (then the pack can't be trained yet).
5. Train on Kaggle with the existing code, starting from the live adapter, briefly and gently:

       train_lora.py --manifest manifests/feedback_train.jsonl --data-root <pack>/data
                     --init-adapter <dresscode-v1 adapter> --max-steps 600 --learning-rate 2e-5

   then evaluate the live and the new adapter on the SAME held-out VITON-HD/DressCode pairs
   (eval_lora.py) and promote the new one only if `gate()` says so; then upload it to the Volume and
   pin its SHA-256 in modal_app.py (LORA_DIR / LORA_SHA256), exactly as for dresscode-v1.

Shoppers' data: run this only with the project owner's go-ahead, on the machine that holds the
service key. The pack stays in backend/data/ (gitignored), goes to Kaggle only as a PRIVATE dataset,
and is deleted when training is done. A shopper who deletes their account takes their photos with
them (gateway/accounts.py removes their whole folder); rebuild the pack before each training run.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable
from pathlib import Path

GOOD_RATING = 4
HARD_RATING = 2
GATE_TOLERANCE = 0.002  # LPIPS / SSIM noise between two runs on the same pairs


def sample_id(job_id: str) -> str:
    """An id that can't be traced back to the shopper (only to the try-on, by whoever holds the DB)."""
    return "feedback:" + hashlib.sha256(job_id.encode()).hexdigest()[:12]


def usable(data: dict) -> bool:
    """A consented try-on rating with its photos kept."""
    t = data.get("training") or {}
    return (data.get("kind") == "tryon" and bool(data.get("consent")) and isinstance(data.get("rating"), int)
            and bool(t.get("garment")) and bool(t.get("results")) and bool(t.get("persons")))


def select(rows: list[dict], min_rating: int = GOOD_RATING) -> tuple[list[dict], list[dict]]:
    """(training, evaluation) feedback_data dicts from user_feedback rows: accepted results for
    training, hard cases for evaluation; everything else (3 stars, no consent) is left out."""
    train, hard = [], []
    for row in rows:
        data = row.get("feedback_data") or {}
        if not usable(data):
            continue
        if data["rating"] >= min_rating and not data.get("problems"):
            train.append(data)
        elif data["rating"] <= HARD_RATING or data.get("problems"):
            hard.append(data)
    return train, hard


Fetch = Callable[[str], Awaitable[bytes]]
Prepare = Callable[[bytes, str], Awaitable[tuple[bytes, bytes] | None]]


async def build(out: Path, rows: list[dict], fetch: Fetch, prepare: Prepare | None,
                min_rating: int = GOOD_RATING) -> dict:
    """Write the pack under `out` (data/feedback/<sample>/..., manifests/feedback_*.jsonl, plan.json);
    returns the plan. `fetch(path)` reads a stored picture; `prepare(result_jpeg, category)` returns
    (mask_png, densepose_png) or None (then the sample is skipped: no person found in it)."""
    train, hard = select(rows, min_rating)
    data_root = out / "data"
    train_records, eval_records, skipped = [], [], 0
    for item in train:
        sid = sample_id(item["job_id"])
        folder = f"feedback/{sid.split(':')[1]}"
        (data_root / folder).mkdir(parents=True, exist_ok=True)
        result = await fetch(item["training"]["results"][0])
        garment = await fetch(item["training"]["garment"])
        record = {
            "person_image_path": f"{folder}/result.jpg",  # the accepted result: the person wearing it
            "cloth_image_path": f"{folder}/garment.jpg",
            "agnostic_mask_path": f"{folder}/mask.png",
            "densepose_path": f"{folder}/densepose.jpg",
            "category": item.get("category") or "upper",
            "source_dataset": "smartfit-feedback",
            "sample_id": sid,
            "garment_caption": item["training"].get("caption") or "garment",
            "rating": item["rating"],
        }
        if prepare is not None:
            masks = await prepare(result, record["category"])
            if masks is None:
                skipped += 1
                continue
            (data_root / record["agnostic_mask_path"]).write_bytes(masks[0])
            (data_root / record["densepose_path"]).write_bytes(masks[1])
        (data_root / record["person_image_path"]).write_bytes(result)
        (data_root / record["cloth_image_path"]).write_bytes(garment)
        train_records.append(record)
    for item in hard:
        sid = sample_id(item["job_id"])
        folder = f"feedback-eval/{sid.split(':')[1]}"
        (data_root / folder).mkdir(parents=True, exist_ok=True)
        persons = item["training"]["persons"]
        person = persons.get("front") or next(iter(persons.values()))
        (data_root / f"{folder}/person.jpg").write_bytes(await fetch(person))
        (data_root / f"{folder}/garment.jpg").write_bytes(await fetch(item["training"]["garment"]))
        eval_records.append({"sample_id": sid, "person_image_path": f"{folder}/person.jpg",
                             "cloth_image_path": f"{folder}/garment.jpg", "category": item.get("category") or "upper",
                             "garment_caption": item["training"].get("caption") or "garment",
                             "rating": item["rating"], "problems": sorted(item.get("problems") or [])})
    (out / "manifests").mkdir(parents=True, exist_ok=True)
    for name, records in (("feedback_train.jsonl", train_records), ("feedback_eval.jsonl", eval_records)):
        (out / "manifests" / name).write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    plan = {"train": len(train_records), "eval": len(eval_records), "skipped_no_person": skipped,
            "masks": prepare is not None, "min_rating": min_rating,
            "problems": {p: sum(p in (r.get("problems") or []) for r in eval_records)
                         for p in ("face", "body", "garment", "colour", "background", "blurry")}}
    (out / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    return plan


def gate(live: dict, new: dict, tol: float = GATE_TOLERANCE) -> tuple[bool, str]:
    """Promote the new adapter? `live` and `new` are eval_lora.py summaries (results.json["summary"])
    of the two adapters on the SAME held-out pairs. Yes only if it is at least as close to the real photos:
    LPIPS not higher and SSIM not lower (within run-to-run noise), so real users' data can make the
    try-on better but never quietly worse."""
    try:
        dl, ds = new["lora_lpips"] - live["lora_lpips"], new["lora_ssim"] - live["lora_ssim"]
    except (KeyError, TypeError):
        return False, "the evaluation summaries are incomplete"
    if dl > tol:
        return False, f"worse: LPIPS {live['lora_lpips']:.4f} -> {new['lora_lpips']:.4f}"
    if ds < -tol:
        return False, f"worse: SSIM {live['lora_ssim']:.4f} -> {new['lora_ssim']:.4f}"
    return True, f"not worse: LPIPS {dl:+.4f}, SSIM {ds:+.4f}"


async def _main(args) -> int:  # pragma: no cover - needs the service key and real storage
    import httpx

    from shared.config import settings
    from shared.supabase_client import service_select, storage_signed_url

    async with httpx.AsyncClient(timeout=60.0) as client:
        rows = await service_select(client, "user_feedback", {
            "select": "feedback_data", "product_id": "like.tryon:*", "feedback_type": "eq.rating", "limit": "10000"})
        train, hard = select(rows, args.min_rating)
        print(f"{len(rows)} try-on ratings: {len(train)} accepted with consent (training), "
              f"{len(hard)} hard cases with consent (evaluation)")
        if args.dry_run:
            return 0

        async def fetch(path: str) -> bytes:
            url = await storage_signed_url(client, settings.storage_bucket_tryon, path)
            res = await client.get(url)
            res.raise_for_status()
            return res.content

        prepare = None
        if not args.no_masks:
            import modal

            tryon = modal.Cls.from_name("smartfit-tryon", "TryOn")()

            async def prepare(result: bytes, category: str):
                got = await tryon.prepare_training.remote.aio(result, category)
                return (got["mask_png"], got["densepose_jpeg"]) if got.get("ok") else None

        plan = await build(Path(args.out), rows, fetch, prepare, args.min_rating)
        print(json.dumps(plan, indent=2))
    return 0


def main() -> int:  # pragma: no cover
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", help="pack folder (keep it under backend/data/, which git ignores)")
    ap.add_argument("--min-rating", type=int, default=GOOD_RATING)
    ap.add_argument("--dry-run", action="store_true", help="only count what would go in")
    ap.add_argument("--no-masks", action="store_true", help="skip the GPU step that makes the masks")
    return asyncio.run(_main(ap.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
