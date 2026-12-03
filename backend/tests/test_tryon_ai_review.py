"""NVIDIA's vision model checks each finished try-on picture (2 Dec 2026, the user's choice)."""

from __future__ import annotations

import asyncio
import io
import json

import httpx
import pytest
from PIL import Image

import services.tryon.main as tryon
from services.tryon import ai_review, gpu_runner
from services.tryon.gpu_runner import ViewOutcome
from shared.config import settings
from tests.test_tryon_service import USER, body, env  # noqa: F401  (the try-on test setup)


def jpeg(colour="red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 80), colour).save(buf, "JPEG")
    return buf.getvalue()


def run_review(handler, garment=None, result=None):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await ai_review.review(c, garment if garment is not None else jpeg("blue"),
                                          result if result is not None else jpeg())
    return asyncio.run(go())


def answer(text: str):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})
    handler.seen = seen
    return handler


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "nv-test")
    monkeypatch.setattr(settings, "nvidia_tryon_review", True)


def test_only_known_problems_are_read_each_once_in_a_fixed_order():
    assert ai_review.parse_problems('{"problems": ["check_body", "check_garment", "check_body"]}') == [
        "check_garment", "check_body"]
    assert ai_review.parse_problems('Sure! ```json\n{"problems": ["check_artifacts", "ugly"]}\n```') == [
        "check_artifacts"]
    assert ai_review.parse_problems('{"problems": []}') == []
    assert ai_review.parse_problems("looks fine") == []
    assert ai_review.parse_problems('{"problems": "check_body"}') == []  # not a list of codes


def test_the_product_and_the_result_are_sent_small_and_without_thinking(key):
    handler = answer('{"problems": ["check_old_clothes"]}')
    big = io.BytesIO()
    Image.new("RGB", (1536, 2048), "white").save(big, "JPEG")
    assert run_review(handler, result=big.getvalue()) == ["check_old_clothes"]
    sent = handler.seen[0]
    assert sent["temperature"] == 0.0 and sent["chat_template_kwargs"] == {"enable_thinking": False}
    parts = sent["messages"][0]["content"]
    assert parts[0]["type"] == "text" and "PRODUCT" in parts[0]["text"]
    images = [p["image_url"]["url"] for p in parts[1:]]
    assert len(images) == 2 and all(u.startswith("data:image/jpeg;base64,") for u in images)
    import base64
    shrunk = Image.open(io.BytesIO(base64.b64decode(images[1].split(",", 1)[1])))
    assert max(shrunk.size) <= 768


@pytest.mark.parametrize("failure", [500, 429, "timeout"])
def test_a_failing_check_never_blocks_the_try_on(key, failure):
    def handler(_request):
        if failure == "timeout":
            raise httpx.ReadTimeout("slow")
        return httpx.Response(failure, json={})
    assert run_review(handler) == []


def test_no_key_or_switched_off_means_no_check(monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    assert run_review(lambda r: pytest.fail("NVIDIA must not be called")) == []
    monkeypatch.setattr(settings, "nvidia_api_key", "nv-test")
    monkeypatch.setattr(settings, "nvidia_tryon_review", False)
    assert run_review(lambda r: pytest.fail("NVIDIA must not be called")) == []


def test_findings_are_shown_with_the_result_and_kept_with_a_reused_one(env, monkeypatch):  # noqa: F811
    client, store, _ = env
    tryon._known_notes.clear()
    runner = gpu_runner.get_runner()
    monkeypatch.setattr(runner, "poll", lambda _cid: ViewOutcome("done", image_jpeg=jpeg(), notes=["arms_drawn"]))
    checked = []

    async def fake_review(_client, garment, result):
        checked.append((bool(garment), bool(result)))
        return ["check_body"]

    monkeypatch.setattr(ai_review, "review", fake_review)
    job = client.post("/tryon", json=body(), headers=USER).json()
    client.get(f"/tryon/{job['job_id']}", headers=USER)  # the fault: drawn once more
    res = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert checked == [(True, True)] * 2  # the product photo and each result
    assert res["accuracy_notes"] == [tryon.ACCURACY_NOTES["arms_drawn"], tryon.ACCURACY_NOTES["check_body"]]
    assert tryon.notes_in(store[res["views"][0]["storage_path"]][:2048]) == ["arms_drawn", "check_body"]
    tryon._jobs.clear()
    again = client.post("/tryon", json=body(), headers=USER).json()
    assert again["views"][0]["cached"] and again["accuracy_notes"] == res["accuracy_notes"]
    assert len(checked) == 2  # a reused picture is not checked again


# ── a faulty picture is drawn once more (2 Dec 2026, the user's choice) ──────


def _retry_case(monkeypatch, reviews: list[list[str]], second_fails: bool = False):
    runner = gpu_runner.get_runner()
    seeds: list[int] = []

    def submit(task):
        seeds.append(task.seed)
        return f"call-{len(seeds)}"

    def poll(call_id):
        if call_id == "call-2" and second_fails:
            return ViewOutcome("failed", error_code="GPU_ERROR")
        return ViewOutcome("done", image_jpeg=jpeg("red" if call_id == "call-1" else "blue"))

    monkeypatch.setattr(runner, "submit", submit)
    monkeypatch.setattr(runner, "poll", poll)
    answers = iter(reviews)

    async def fake_review(_client, _garment, _result):
        return next(answers)

    monkeypatch.setattr(ai_review, "review", fake_review)
    return seeds


def _shown_colour(store, res):
    img = Image.open(io.BytesIO(store[res["views"][0]["storage_path"]])).convert("RGB")
    return img.getpixel((30, 40))


def test_a_faulty_picture_is_drawn_once_more_and_the_better_one_shown(env, monkeypatch):  # noqa: F811
    client, store, _ = env
    tryon._known_notes.clear()
    seeds = _retry_case(monkeypatch, [["check_body", "check_garment"], []])
    job = client.post("/tryon", json=body(), headers=USER).json()
    first = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert first["status"] == "running"  # being drawn again
    res = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert res["status"] == "done" and len(seeds) == 2 and seeds[1] != seeds[0]
    assert _shown_colour(store, res)[2] > 150  # the second (blue) picture: no faults
    assert res["accuracy_notes"] == []


def test_when_the_second_try_is_worse_the_first_is_shown(env, monkeypatch):  # noqa: F811
    client, store, _ = env
    tryon._known_notes.clear()
    _retry_case(monkeypatch, [["check_body"], ["check_body", "check_artifacts"]])
    job = client.post("/tryon", json=body(), headers=USER).json()
    client.get(f"/tryon/{job['job_id']}", headers=USER)
    res = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert _shown_colour(store, res)[0] > 150  # the first (red) picture
    assert res["accuracy_notes"] == [tryon.ACCURACY_NOTES["check_body"]]


def test_a_failed_second_try_still_shows_the_first(env, monkeypatch):  # noqa: F811
    client, store, _ = env
    tryon._known_notes.clear()
    _retry_case(monkeypatch, [["check_old_clothes"]], second_fails=True)
    job = client.post("/tryon", json=body(), headers=USER).json()
    client.get(f"/tryon/{job['job_id']}", headers=USER)
    res = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert res["status"] == "done" and _shown_colour(store, res)[0] > 150
    assert res["accuracy_notes"] == [tryon.ACCURACY_NOTES["check_old_clothes"]]


def test_a_clean_picture_is_never_drawn_again_and_retry_can_be_switched_off(env, monkeypatch):  # noqa: F811
    client, _, _ = env
    tryon._known_notes.clear()
    seeds = _retry_case(monkeypatch, [[]])
    job = client.post("/tryon", json=body(), headers=USER).json()
    assert client.get(f"/tryon/{job['job_id']}", headers=USER).json()["status"] == "done"
    assert len(seeds) == 1
    tryon._jobs.clear()
    tryon._known_results.clear()
    monkeypatch.setattr(settings, "tryon_ai_retry", False)
    seeds = _retry_case(monkeypatch, [["check_body"]])
    job = client.post("/tryon", json=body("outfitters:dress"), headers=USER).json()
    res = client.get(f"/tryon/{job['job_id']}", headers=USER).json()
    assert res["status"] == "done" and len(seeds) == 1  # only warned
    assert res["accuracy_notes"] == [tryon.ACCURACY_NOTES["check_body"]]
