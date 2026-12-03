"""3 Dec 2026: hairstyle previews from the LightX API (no Modal), the stylist's face-shape table and the
skin-tone colour tip."""

import json

import cv2
import httpx
import numpy as np
import pytest

from services.hairstyle import gpu_client, lightx_client
from services.hairstyle.face_style_fit import colour_tip, shape_fit
from shared.config import settings


def _fake_lightx(statuses: list[str]):
    """A pretend LightX: an upload slot, the PUT, orders, then each status in turn, then the picture."""
    seen = {"put": 0, "orders": [], "polls": 0}
    out = cv2.imencode(".jpg", np.full((700, 600, 3), 90, np.uint8))[1].tobytes()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/uploadImageUrl"):
            assert request.headers["x-api-key"] == "test-key"
            return httpx.Response(200, json={"statusCode": 2000, "message": "SUCCESS", "body": {
                "uploadImage": "https://s3.example/put", "imageUrl": "https://cdn.example/photo.jpg"}})
        if url == "https://s3.example/put":
            seen["put"] += 1
            return httpx.Response(200)
        if url.endswith("/hairstyle"):
            body = json.loads(request.content)
            assert body["imageUrl"] == "https://cdn.example/photo.jpg"
            seen["orders"].append(body["textPrompt"])
            return httpx.Response(200, json={"statusCode": 2000, "body": {"orderId": f"o{len(seen['orders'])}",
                                                                         "status": "init"}})
        if url.endswith("/order-status"):
            i = min(seen["polls"], len(statuses) - 1)
            seen["polls"] += 1
            st = statuses[i]
            return httpx.Response(200, json={"statusCode": 2000, "body": {
                "status": st, **({"output": "https://cdn.example/out.jpg"} if st == "active" else {})}})
        if url == "https://cdn.example/out.jpg":
            return httpx.Response(200, content=out)
        return httpx.Response(404)

    return httpx.MockTransport(handler), seen


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(settings, "lightx_api_key", "test-key")
    monkeypatch.setattr(lightx_client, "FIRST_WAIT", 0)
    monkeypatch.setattr(lightx_client, "POLL_EVERY", 0)


def test_every_style_is_drawn_from_one_upload_in_the_photos_own_frame(key):
    transport, seen = _fake_lightx(["init", "active"])
    photo = np.full((1200, 900, 3), 120, np.uint8)
    sent, drawn, failed = lightx_client.draw(photo, {"a": "Pompadour", "b": "Undercut"}, transport=transport)
    assert seen["put"] == 1 and len(seen["orders"]) == 2 and not failed
    sent_img = cv2.imdecode(np.frombuffer(sent, np.uint8), cv2.IMREAD_COLOR)
    for jpeg in drawn.values():  # the same size as the photo sent, so before/after line up
        assert cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR).shape == sent_img.shape


def test_a_failed_style_is_reported_and_the_others_kept(key):
    transport, _ = _fake_lightx(["failed"])
    _, drawn, failed = lightx_client.draw(np.full((800, 600, 3), 120, np.uint8), {"a": "x"}, transport=transport)
    assert not drawn and "a" in failed


def test_no_key_no_call(monkeypatch):
    monkeypatch.setattr(settings, "lightx_api_key", "")
    assert not lightx_client.enabled()
    with pytest.raises(lightx_client.LightXError):
        lightx_client.draw(np.zeros((600, 600, 3), np.uint8), {"a": "x"})


def test_photos_are_sent_between_512_and_1536_px():
    big, size = lightx_client.prepare(np.zeros((4000, 3000, 3), np.uint8))
    assert max(size) == 1536
    small, size = lightx_client.prepare(np.zeros((400, 300, 3), np.uint8))
    assert min(size) == 512


def test_the_prompt_removes_the_old_hair_and_keeps_the_rest():
    p = lightx_client.prompt_for("Pompadour", "high top", "black")
    assert "Replace all of the original hair" in p and "black" in p and "same face" in p


def test_modal_hair_is_off_unless_asked_for(monkeypatch):
    monkeypatch.setattr(settings, "hairstyle_backend", "modal")
    monkeypatch.setattr(settings, "hairstyle_engine", "auto")
    gpu_client.reset()
    assert not gpu_client.enabled() and not gpu_client.qwen_enabled()
    monkeypatch.setattr(settings, "hairstyle_engine", "modal")
    assert gpu_client.modal_allowed()


@pytest.mark.parametrize("gender,shape,good,bad", [
    ("male", "round", "Pompadour", "Buzz Cut"),
    ("male", "oblong", "Textured Fringe (Mop Top)", "Pompadour"),
    ("female", "round", "Long Layers", "Short Curly Set"),
    ("female", "oblong", "Blunt Bangs Bob", "Sleek Long Straight"),
])
def test_the_face_shape_table(gender, shape, good, bad):
    assert shape_fit(good, gender, shape)[0] > 0 and shape_fit(good, gender, shape)[1]
    assert shape_fit(bad, gender, shape)[0] < 0


def test_colour_tip_from_undertone_or_skin_depth():
    assert "chestnut" in colour_tip("warm", None)
    assert "jet black" in colour_tip("Cool", "medium")
    assert "espresso" in colour_tip(None, "Deep")
    assert "honey" in colour_tip(None, "light brown") or "honey" in colour_tip(None, "fair")
    assert colour_tip(None, None) is None


def test_line_up_leaves_the_drawing_alone_without_a_face_model(monkeypatch):
    import services.hairstyle.main as hair_main

    monkeypatch.setattr(hair_main, "_mesh", None)
    jpeg = cv2.imencode(".jpg", np.full((64, 64, 3), 100, np.uint8))[1].tobytes()
    assert hair_main.line_up(jpeg, jpeg) is jpeg
