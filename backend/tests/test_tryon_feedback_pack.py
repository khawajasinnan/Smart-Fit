"""The try-on retrain kit (services/tryon/lora/feedback_pack.py, 22 Nov 2026): only what shoppers
agreed to share, nothing that names them, and a new model only if it isn't worse."""

import asyncio
import json

from services.tryon.lora import feedback_pack as fp

USER = "3f1c2b7e-0000-4000-8000-000000000abc"


def row(job, rating, problems=(), consent=True, photos=True, category="dress"):
    folder = f"{USER}/training/{job}"
    training = {"persons": {"front": f"{folder}/person_front.jpg"}, "garment": f"{folder}/garment.jpg",
                "results": [f"{USER}/{job}-result.jpg"], "caption": "mint kurta"} if photos else None
    return {"feedback_data": {"kind": "tryon", "rating": rating, "problems": list(problems), "consent": consent,
                              "training": training, "job_id": job, "category": category}}


ROWS = [row("j-good", 5), row("j-ok-but-blurry", 4, ["blurry"]), row("j-bad", 1, ["face", "background"]),
        row("j-meh", 3), row("j-no-consent", 5, consent=False, photos=False),
        {"feedback_data": {"kind": "look", "rating": 5}}]


def test_only_consented_ratings_are_used_accepted_for_training_hard_cases_for_evaluation():
    train, hard = fp.select(ROWS)
    assert [d["job_id"] for d in train] == ["j-good"]
    assert sorted(d["job_id"] for d in hard) == ["j-bad", "j-ok-but-blurry"]  # a problem ticked = hard case


def test_the_pack_has_the_training_format_and_nothing_that_names_the_shopper(tmp_path):
    store = {f"{USER}/j-good-result.jpg": b"RESULT", f"{USER}/training/j-good/garment.jpg": b"GARMENT",
             f"{USER}/training/j-bad/person_front.jpg": b"PERSON", f"{USER}/training/j-bad/garment.jpg": b"G2",
             f"{USER}/training/j-ok-but-blurry/person_front.jpg": b"P3",
             f"{USER}/training/j-ok-but-blurry/garment.jpg": b"G3"}

    async def fetch(path):
        return store[path]

    async def prepare(result, category):
        assert result == b"RESULT" and category == "dress"
        return b"MASK", b"POSE"

    plan = asyncio.run(fp.build(tmp_path, ROWS, fetch, prepare))
    assert plan["train"] == 1 and plan["eval"] == 2 and plan["problems"]["face"] == 1
    rec = json.loads((tmp_path / "manifests" / "feedback_train.jsonl").read_text().strip())
    for key in ("person_image_path", "cloth_image_path", "agnostic_mask_path", "densepose_path", "category",
                "source_dataset", "sample_id", "garment_caption"):  # what data.py requires
        assert key in rec
    data = tmp_path / "data"
    assert (data / rec["person_image_path"]).read_bytes() == b"RESULT"
    assert (data / rec["agnostic_mask_path"]).read_bytes() == b"MASK"
    everything = "".join(p.read_text(errors="ignore") for p in tmp_path.rglob("*.json*")) + \
        "".join(str(p) for p in tmp_path.rglob("*"))
    assert USER not in everything and "j-good" not in everything  # hashed ids only


def test_a_result_with_no_person_found_is_left_out(tmp_path):
    async def fetch(path):
        return b"x"

    async def no_person(result, category):
        return None

    plan = asyncio.run(fp.build(tmp_path, [row("j-good", 5)], fetch, no_person))
    assert plan["train"] == 0 and plan["skipped_no_person"] == 1


def test_a_new_adapter_goes_live_only_if_it_is_not_worse():
    live = {"lora_lpips": 0.120, "lora_ssim": 0.850}
    assert fp.gate(live, {"lora_lpips": 0.118, "lora_ssim": 0.851})[0]
    assert fp.gate(live, {"lora_lpips": 0.1215, "lora_ssim": 0.8495})[0]  # within run-to-run noise
    ok, why = fp.gate(live, {"lora_lpips": 0.130, "lora_ssim": 0.86})
    assert not ok and "LPIPS" in why
    assert not fp.gate(live, {"lora_lpips": 0.119, "lora_ssim": 0.84})[0]
    assert not fp.gate(live, {"lora_ssim": 0.9})[0]  # incomplete
