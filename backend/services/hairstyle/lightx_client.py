"""Hairstyle previews from the LightX AI Hairstyle API (3 Dec 2026, the user: "use a simple api key for
hairstyle which gives the best results ... the original hair ... should be removed ... and don't use modal
credits"). No GPU of ours: the photo goes to LightX, which redraws the hair from a text description.

    https://docs.lightxeditor.com/api/ai-hairstyle   (key: LIGHTX_API_KEY in the repo-root .env)

The flow (their v2 API): ask for an upload slot (POST /uploadImageUrl), PUT the JPEG there, then one
POST /hairstyle per style with the uploaded image's URL and a text prompt; each returns an order id that is
polled (POST /order-status) until "active" (its output URL) or "failed". One image costs one credit; a
failed one costs nothing. A sign-up gives 25 free credits. Photos: JPEG/PNG, 512-5 MB.

Every picked style is asked for at once (threads), so 4 styles take about as long as one (~15 s).
"""

from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import httpx
import numpy as np

from shared.config import settings

logger = logging.getLogger("smartfit.hairstyle.lightx")

BASE = "https://api.lightxeditor.com/external/api/v2"
MAX_SIDE = 1536  # sent at most this big: plenty for a face, well under their 5 MB
MIN_SIDE = 512  # their minimum
FIRST_WAIT = 6.0  # an image takes ~15 s: the first status check after this
POLL_EVERY = 3.0  # their advice: every 3 seconds
MAX_POLLS = 12  # they mention 5 retries; a little more is allowed for a slow moment, then it is given up


class LightXError(RuntimeError):
    """LightX refused or failed (no key, no credits, a bad photo, a timeout)."""


def enabled() -> bool:
    return bool(settings.lightx_api_key)


def _headers() -> dict:
    return {"x-api-key": settings.lightx_api_key, "Content-Type": "application/json"}


def _body(resp: httpx.Response) -> dict:
    """The JSON's "body" (their replies: {"statusCode": 2000, "message": "SUCCESS", "body": {...}})."""
    try:
        data = resp.json()
    except ValueError as exc:
        raise LightXError(f"LightX answered HTTP {resp.status_code} without JSON") from exc
    if resp.status_code >= 400 or (isinstance(data, dict) and data.get("statusCode") not in (None, 2000)):
        msg = data.get("message") if isinstance(data, dict) else str(data)
        raise LightXError(f"LightX: HTTP {resp.status_code} {msg}")
    body = data.get("body", data) if isinstance(data, dict) else {}
    return body if isinstance(body, dict) else {}


def prepare(img_bgr: np.ndarray) -> tuple[bytes, tuple[int, int]]:
    """The photo as LightX takes it (JPEG, 512..1536 px a side), and its size (w, h)."""
    h, w = img_bgr.shape[:2]
    scale = min(1.0, MAX_SIDE / max(h, w))
    if min(h, w) * scale < MIN_SIDE:
        scale = MIN_SIDE / min(h, w)
    if abs(scale - 1.0) > 1e-3:
        img_bgr = cv2.resize(img_bgr, (round(w * scale), round(h * scale)),
                             interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise LightXError("the photo couldn't be encoded")
    return buf.tobytes(), (img_bgr.shape[1], img_bgr.shape[0])


def prompt_for(name: str, traits: str, hair_colour: str | None = None) -> str:
    """What LightX is asked to draw: the style, its look, and what must stay the same."""
    colour = f"the same natural {hair_colour} hair colour" if hair_colour else "the person's own natural hair colour"
    look = f" ({traits})" if traits else ""
    return (f"{name}{look}. Replace all of the original hair with this hairstyle, none of the old hair left. "
            f"Keep {colour}, the same face, skin tone, beard, glasses, clothes and background. Realistic.")


def upload(client: httpx.Client, jpeg: bytes) -> str:
    slot = _body(client.post(f"{BASE}/uploadImageUrl", headers=_headers(),
                             json={"uploadType": "imageUrl", "size": len(jpeg), "contentType": "image/jpeg"}))
    put_url, image_url = slot.get("uploadImage"), slot.get("imageUrl")
    if not put_url or not image_url:
        raise LightXError("LightX gave no upload slot")
    r = client.put(put_url, content=jpeg, headers={"Content-Type": "image/jpeg"})
    if r.status_code >= 300:
        raise LightXError(f"the photo upload failed (HTTP {r.status_code})")
    return image_url


def _one(client: httpx.Client, image_url: str, prompt: str, size: tuple[int, int]) -> bytes:
    order = _body(client.post(f"{BASE}/hairstyle", headers=_headers(),
                              json={"imageUrl": image_url, "textPrompt": prompt})).get("orderId")
    if not order:
        raise LightXError("LightX gave no order id")
    time.sleep(FIRST_WAIT)
    for _ in range(MAX_POLLS):
        st = _body(client.post(f"{BASE}/order-status", headers=_headers(), json={"orderId": order}))
        status = st.get("status")
        if status == "active" and st.get("output"):
            r = client.get(st["output"])
            r.raise_for_status()
            out = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
            if out is None:
                raise LightXError("LightX's picture couldn't be read")
            if (out.shape[1], out.shape[0]) != size:  # the same frame as the photo sent, for before/after
                out = cv2.resize(out, size, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 92])
            return buf.tobytes()
        if status == "failed":
            raise LightXError("LightX couldn't draw this style")
        time.sleep(POLL_EVERY)
    raise LightXError("LightX took too long")


def draw(img_bgr: np.ndarray, prompts: dict[str, str],
         transport: httpx.BaseTransport | None = None) -> tuple[bytes, dict[str, bytes], dict[str, str]]:
    """(the photo as sent, {style id: JPEG of the photo with that hairstyle}, {style id: why it failed}).
    Raises LightXError when nothing could be started (no key, no credits, upload refused)."""
    if not enabled():
        raise LightXError("no LightX key")
    jpeg, size = prepare(img_bgr)
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), transport=transport) as client:
        image_url = upload(client, jpeg)
        done: dict[str, bytes] = {}
        failed: dict[str, str] = {}
        with ThreadPoolExecutor(max_workers=max(1, len(prompts))) as pool:
            futures = {sid: pool.submit(_one, client, image_url, p, size) for sid, p in prompts.items()}
            for sid, fut in futures.items():
                try:
                    done[sid] = fut.result()
                except Exception as exc:  # noqa: BLE001 - one style failing must not lose the others
                    failed[sid] = str(exc)[:200]
                    logger.info("LightX style %s not drawn: %s", sid, exc)
    logger.info("LightX drew %d of %d styles", len(done), len(prompts))
    return jpeg, done, failed
