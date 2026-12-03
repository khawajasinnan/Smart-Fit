"""Virtual try-on service — SRDS SFR-026 (2D try-on), SFR-027 (unavailable
handling), SFR-028 (zoomable display, served as image URLs), SF-UC-06.

One job = one garment on 1-4 photos of the user (front, right, back, left).
The garment is a catalog product (product_id) or a photo of the user's own
clothes (garment: photo + top/bottom/dress), which is never stored.
Each photo becomes one 2D try-on image (IDM-VTON + the DressCode LoRA, spec
§23.8/§23.20); the app shows them as a drag-to-spin 360° view.

    POST /tryon            start a job -> 202 {job_id, ...}        (async, spec §8.6)
    GET  /tryon/{job_id}   poll; finished views get signed URLs
    POST /tryon/sign       fresh signed URLs for saved results (wardrobe)

Results are stored in the private `tryon-results` bucket under the user's own
folder and handed out only as time-limited signed URLs (SRDS §4.2). A view
already generated for the same photo + product + model is reused, never
regenerated (spec §13.2). The user id comes from the gateway, which verified
the user's token (x-user-id).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import math
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from urllib.parse import quote

import httpx
from fastapi import Header
from fastapi.concurrency import run_in_threadpool
from PIL import Image

from services.tryon import imaging, person_keep, warping
from services.tryon.gpu_runner import Runner, ViewOutcome, ViewTask, get_runner, runner_error
from services.tryon import ai_review, spin3d
from shared import catalog_store
from shared.config import settings
from shared.feed_brands import brand_name
from shared.head_crop import crop_head
from shared.schemas.catalog import ScrapedProduct
from shared.schemas.errors import AppError, ErrorEnvelope
from shared.schemas.tryon import (
    VIEW_ORDER,
    MAX_SAVED_TRYONS,
    CustomGarment,
    SavedTryOn,
    SavedTryOnList,
    SaveTryOnRequest,
    SignRequest,
    SignResponse,
    Spin3DJob,
    TryOnFit,
    TryOnFeedbackRequest,
    TryOnDetails,
    TryOnFeedbackResponse,
    TryOnJob,
    TryOnJobRequest,
    TryOnViewResult,
)
from shared.service_app import create_service_app
from shared.size_fit import clean_body, own_garment_fit, size_fit
from shared.size_estimate import LETTER_ORDER, letter_sizes, same_size, standard_size
from shared.supabase_client import (
    service_select,
    service_upsert,
    storage_download,
    storage_signed_url,
    storage_upload,
)
from shared.taxonomy import subcategory_of

logger = logging.getLogger("smartfit.tryon")

REQUIREMENTS = "SFR-026, SFR-027, SFR-028"
IDM_CATEGORY = {"upper": "upper_body", "lower": "lower_body", "dress": "dresses"}
MAX_GARMENT_BYTES = 12_000_000
GARMENT_CANDIDATES = 8  # product photos checked for a flat-lay (Outfitters' are often the 6th to 8th)


@dataclass
class _View:
    angle: str
    cache_key: str
    status: str = "queued"
    call_id: str | None = None
    storage_path: str | None = None
    error_code: str | None = None
    message: str | None = None
    cached: bool = False
    fitting_path: str | None = None  # the cloth-warping preview (warping.py), once made
    notes: list[str] = field(default_factory=list)  # accuracy note codes (ACCURACY_NOTES), from the GPU
    photo_notes: list[str] = field(default_factory=list)  # from the photo check (imaging.photo_quality)
    # 2 Dec 2026 (the user's choice): a picture the AI check finds faulty is drawn once more with another
    # seed, and the one with fewer faults is shown. `task` = what was sent; `first` = the first try's
    # (picture, notes, fault count) while the second is drawn.
    task: ViewTask | None = None
    retried: bool = False
    first: tuple[bytes, list[str], int] | None = None


@dataclass
class _Spin:
    """The 3D turn of a job's front picture (spin3d.py)."""

    status: str  # running | done | failed
    started: float
    call_id: str | None = None
    paths: list[str] = field(default_factory=list)
    message: str | None = None
    mode: str = "modal"


@dataclass
class _Job:
    job_id: str
    user_id: str
    product_id: str
    category: str
    model_version: str
    mode: str
    started: float
    views: list[_View]
    fit: TryOnFit | None = None
    # kept only while the job lives (tryon_job_ttl_seconds), so a rating given WITH consent can keep
    # them for retraining (POST /tryon/{job_id}/feedback); never written anywhere without consent
    photos: dict[str, bytes] = field(default_factory=dict)
    note: str | None = None
    details: TryOnDetails | None = None
    garment_jpeg: bytes = b""
    caption: str = ""
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    tasks: list[asyncio.Task] = field(default_factory=list)  # fitting previews in progress
    spin: _Spin | None = None  # the 3D turn, once asked for (spin3d.py)

    @property
    def active(self) -> bool:
        return any(v.status in ("queued", "running") for v in self.views)


_jobs: dict[str, _Job] = {}
RETRY_SEED_STEP = 7919  # the second try's seed: far from the first, the same every time (reproducible)

# What in the user's photo made the model guess (person_keep.accuracy_notes and the GPU app),
# shown with the result so the user knows why it is less exact (24 Nov 2026, the user's request).
ACCURACY_NOTES = {
    "arms_drawn": "Your arms were covered in your photo, so the bare arms here are drawn by the AI in your skin "
                  "tone: their exact shape may differ from yours.",
    "legs_drawn": "Your legs were covered in your photo, so the bare legs here are drawn by the AI and may differ "
                  "from yours.",
    "short_bottom": "The AI drew the trousers shorter than in the store's photo, so some bare leg shows: the real "
                    "outfit is longer.",
    "loose_clothes": "Loose clothes in your photo hide your body's shape, so how this sits at the chest and waist is "
                     "estimated. A photo in fitted clothes gives a truer fit.",
    "hands_in_front": "Your hands are in front of your body, so the garment behind them is guessed. Arms by your "
                      "sides give a more exact result.",
    "hair_over": "Your hair covers part of the garment, so the garment under it is guessed.",
    "object_over": "Something you're carrying covers your clothes, so the garment there is guessed.",
    "cut_at_hips": "Your photo ends above your hips, so this top's length is a guess.",
    "layered": "Your own trousers aren't in the photo, so your own long top is kept below the new one instead of "
               "the AI inventing what's under it.",
    "own_sleeves": "Your arms are covered in your photo, so your own sleeves are kept where this garment leaves "
                   "the arms bare, instead of the AI drawing bare arms.",
    "limbs_trimmed": "The AI drew part of an arm or leg bigger than yours; that part was removed so your body keeps "
                     "its real size.",
    "low_res": "You're small in this photo, so fine details (buttons, embroidery) are less exact. Come closer or "
               "use a sharper photo.",
    "plain_result": "This picture couldn't be laid back into your original photo, so your face, hands or background "
                    "may look slightly different.",
    "photo_dark": "Your photo is quite dark, so colours and fabric details are less exact. Daylight or a bright room "
                  "gives a truer result.",
    "photo_blurry": "Your photo is a little blurry, so edges and details are softer. Hold the phone still or tap to "
                    "focus before taking it.",
    "photo_bright": "Parts of your photo are washed out by bright light, so details there are guessed.",
    # 2 Dec 2026: an AI check (NVIDIA's vision model, ai_review.py) looked at the finished picture
    "check_garment": "An AI check noticed the garment's colour or pattern here differs from the store's photo. "
                     "The real item looks like the product photo.",
    "check_shape": "An AI check noticed this garment's length or sleeves differ from the store's photo. The real "
                   "item is cut like the product photo.",
    "check_body": "An AI check noticed part of your body looks drawn wrongly here (hands, arms or face). "
                  "A photo with arms by your sides and a clear view usually fixes it.",
    "check_old_clothes": "An AI check noticed part of your own clothes still shows under or around the new "
                         "garment. A photo in fitted clothes gives a cleaner result.",
    "check_artifacts": "An AI check noticed smudges or broken patches in this picture. Please try again with a "
                       "sharper, well-lit photo.",
}


def _accuracy_notes(views: list[_View]) -> list[str]:
    """Each note once, in the order they came, naming the photos it applies to when only some."""
    angles: dict[str, list[str]] = {}
    for v in views:
        for code in [*v.photo_notes, *v.notes] if v.status == "done" else v.photo_notes:
            if code in ACCURACY_NOTES:
                angles.setdefault(code, [])
                if v.angle not in angles[code]:
                    angles[code].append(v.angle)
    done = [v for v in views if v.status == "done"]
    out = []
    for code, which in angles.items():
        text = ACCURACY_NOTES[code]
        if len(done) > 1 and len(which) < len(done):
            text += f" ({', '.join(which)} photo{'s' if len(which) > 1 else ''})"
        out.append(text)
    return out
_known_results: dict[str, str] = {}  # cache_key -> storage path (this process)
_client: httpx.AsyncClient | None = None


@asynccontextmanager
def _warm_gpu_client() -> None:
    """Connect to the GPU backend once at start-up, so the first try-on doesn't pay for it."""
    try:
        runner = get_runner() if settings.tryon_backend else None
        warm = getattr(runner, "warm", None)
        if warm is not None:
            warm()
    except Exception as exc:  # noqa: BLE001 - only a head start; a real request reports errors
        logger.info("GPU client warm-up skipped (%s)", type(exc).__name__)


async def lifespan(_app):
    global _client
    _client = httpx.AsyncClient(follow_redirects=True, headers={"User-Agent": settings.scraper_user_agent})
    warm_up = asyncio.create_task(run_in_threadpool(_warm_gpu_client))
    try:
        yield
    finally:
        warm_up.cancel()
        await _client.aclose()
        _client = None


def _health() -> dict:
    runner = get_runner() if settings.tryon_backend else None
    return {
        "implemented": True,
        "backend": settings.tryon_backend or "not connected",
        "connected": runner is not None,
        "backend_error": runner_error(),
        "test_mode": settings.tryon_backend == "mock",
        "active_jobs": sum(1 for j in _jobs.values() if j.active),
    }


app = create_service_app(
    "tryon",
    "SmartFit Try-On Service",
    "2D diffusion virtual try-on (IDM-VTON + DressCode LoRA) with a 4-photo 360° view (SFR-026..028).",
    lifespan=lifespan,
    health_extra=_health,
)


# ── helpers ──────────────────────────────────────────────────────────────────


def _http() -> httpx.AsyncClient:
    if _client is None:  # TestClient without lifespan
        raise RuntimeError("try-on HTTP client not started")
    return _client


_GONE_MESSAGES = {
    "gone": "{brand} no longer sells this item, so it can't be tried on. Try something similar instead.",
    "sold_out": "This item is sold out at {brand} in every size, so it can't be tried on right now.",
    "not_clothing": "Try-on isn't available for this item. You can still see its photos.",
    "unknown_brand": "This item isn't in our catalog any more, so it can't be tried on.",
}


async def _recheck_at_store(product_id: str) -> dict:
    """The scraper's {"status", "product"} for a product missing from the catalog."""
    try:
        res = await _http().post(
            f"{settings.scraper_url.rstrip('/')}/catalog/products/{quote(product_id, safe=':')}/recheck",
            timeout=45.0,
        )
        res.raise_for_status()
        data = res.json()
        return data if isinstance(data, dict) else {"status": "unreachable"}
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Product re-check failed for %s: %s", product_id, type(exc).__name__)
        return {"status": "unreachable"}


async def _find_product(product_id: str) -> ScrapedProduct:
    """The catalog product, or, when the catalog no longer has it (the daily
    refresh keeps each brand's newest items, so saved items can drop out), the
    same product re-checked at the brand's store by the scraper and saved back.
    Never a bare 404: the app always gets a reason it can show."""
    product = await catalog_store.get_product(_http(), product_id)
    if product is not None:
        return product
    data = await _recheck_at_store(product_id)
    status = data.get("status")
    if status == "available" and data.get("product"):
        return ScrapedProduct.model_validate(data["product"])
    brand = brand_name(product_id.partition(":")[0]) if ":" in product_id else "The store"
    if status == "unreachable":
        raise AppError(503, "STORE_UNREACHABLE",
                       f"We couldn't reach {brand}'s store to check this item. Please try again in a minute.",
                       headers={"Retry-After": "60"})
    template = _GONE_MESSAGES.get(status or "", _GONE_MESSAGES["unknown_brand"])
    raise _unavailable("gone", template.format(brand=brand))


def _require_user(x_user_id: str | None) -> str:
    if not x_user_id:
        raise AppError(401, "UNAUTHORIZED", "Please log in to use virtual try-on.")
    return x_user_id


def _unavailable(reason: str, message: str) -> AppError:
    # SFR-027: a first-class state the app shows with alternatives (product photos, the store page).
    return AppError(422, "TRYON_UNAVAILABLE", message, {"reason": reason})


def _require_runner() -> Runner:
    runner = get_runner() if settings.tryon_backend else None
    if runner is None:
        raise AppError(
            503,
            "TRYON_NOT_CONNECTED",
            "Virtual try-on isn't connected to its GPU yet. Please try again later.",
            {"backend": settings.tryon_backend or None},
        )
    return runner


def _lora_for(category: str) -> bool:
    enabled = {c.strip() for c in settings.tryon_lora_categories.split(",") if c.strip()}
    return settings.lora_weights_enabled and category in enabled


def _model_version(use_lora: bool) -> str:
    return f"idm-vton+{settings.tryon_lora_version}" if use_lora else "idm-vton"


# Bumped when the generation itself changes, so older cached results are made again
# (20 Nov 2026: hair kept, sleeve length in the caption; then the old top's sleeves over the
# trousers repainted too, top_mask.py; no invented tattoos or watches on the skin it paints).
# 21 Nov 2026: the person is kept (face, beard, hands, body width, pose, background at full
# resolution; only the clothes change), the garment is zoomed, upscaled and cut out of model photos.
# 22 Nov 2026: the background behind the old clothes is rebuilt by LaMa, the garment's edge comes from
# a person cut-out (BiRefNet), masks have smooth edges (no grey bands, white spots or stair steps).
# 24 Nov 2026: the body's width is its outline (clothes and arms, capped by DensePose's body), a full
# outfit with trousers may paint bare legs, a short top over a long one keeps the long one below.
PIPELINE_REVISION = "2026-12-02-hands-front-skin-arms"  # 1-2 Dec fixes: old pictures are never reused


def _cache_key(person_jpeg: bytes, item_id: str, garment_ref: str, version: str, mode: str,
               caption: str = "") -> str:
    """Same photo + same garment + same model = same result (spec §13.2).
    garment_ref is the product photo's URL, or the hash of an uploaded garment photo."""
    h = hashlib.sha256()
    for part in (person_jpeg, item_id.encode(), garment_ref.encode(), version.encode(),
                 f"{settings.tryon_steps}:{settings.tryon_seed}:{mode}".encode(), caption.encode(),
                 PIPELINE_REVISION.encode()):
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()[:40]


@dataclass
class _Garment:
    item_id: str  # catalog product id, or "custom:<hash>" for the user's own clothes
    category: str  # "upper" | "lower" | "dress"
    jpeg: bytes  # framed 768x1024
    ref: str  # cache reference (product photo URL or uploaded photo hash)
    caption: str
    note: str | None = None  # shown with the result (e.g. the full look of the store photo)
    cover_legs: bool = False  # a full outfit with trousers: its name says so (person_keep.has_bottom)


async def _fetch_image(url: str) -> Image.Image | None:
    try:
        res = await _http().get(url, timeout=20.0)
    except httpx.HTTPError:
        return None
    if res.status_code != 200 or len(res.content) > MAX_GARMENT_BYTES:
        return None
    try:
        return imaging.open_image(res.content)
    except AppError:
        return None


async def _people_in_photo(img: Image.Image) -> int | None:
    """How many people the CV service sees in a product photo; None if it can't say."""
    try:
        res = await _http().post(f"{settings.cv_analysis_url.rstrip('/')}/pose/check", timeout=30.0,
                                 json={"image_base64": base64.b64encode(imaging.to_jpeg(img)).decode()})
        people = res.json().get("people") if res.status_code == 200 else None
        return people if isinstance(people, int) else None
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        logger.info("people count unavailable (%s)", type(exc).__name__)
        return None


async def _garment(product: ScrapedProduct) -> tuple[Image.Image, str, bool]:
    """The product photo to try on: the garment alone (IDM-VTON's best input)
    among the first few photos, else the main photo.

    1. A flat-lay: the garment on a plain light background, standing out from
       it. Studio photos of a model on a plain background look the same to the
       background test (20 Nov 2026: Outfitters' first photo, a model in a tee
       AND trousers, was taken as the tee's flat-lay), so a candidate must also
       have nobody in it. If the CV service can't say, the background test
       decides, as before.
    2. Else a studio shot the CV service says has nobody in it: a white garment
       on a pale grey backdrop is too faint for test 1 (20 Nov 2026: a white
       cropped shirt's real flat-lay was skipped, the model photo was used, and
       the try-on came out with dark sleeves the shirt doesn't have).
    3. Else the main photo.
    The third value: True when the photo is the garment alone (1. or 2.), False for a model photo."""
    urls = [product.image_url] + [u for u in product.image_urls if u != product.image_url]
    urls = urls[:GARMENT_CANDIDATES]
    # fetched together (20 Nov 2026: one after another took up to ~9 s of a try-on's start)
    images = await asyncio.gather(*(_fetch_image(u) for u in urls))
    loaded = [(img, url) for url, img in zip(urls, images, strict=True) if img is not None]
    if not loaded:
        raise _unavailable("garment_image", "We couldn't load this product's photo from the store right now. "
                                            "Please try again, or view it on the store.")
    faint: list[tuple[Image.Image, str]] = []
    for img, url in loaded:
        if imaging.looks_like_flatlay(img):
            if not await _people_in_photo(img):
                return img, url, True
        elif imaging.plain_backdrop(img):
            faint.append((img, url))
    for img, url in faint:
        if await _people_in_photo(img) == 0:  # known to be empty: an unknown count isn't enough here
            return img, url, True
    return (*loaded[0], False)


async def _garment_sleeve(jpeg: bytes) -> str | None:
    """Sleeve length seen in the garment photo (FashionCLIP, recommendation service);
    None when it isn't sure or can't be reached (the caption then has none)."""
    try:
        res = await _http().post(f"{settings.recommendation_url.rstrip('/')}/garment/check", timeout=30.0,
                                 json={"image_base64": base64.b64encode(jpeg).decode()})
        sleeve = res.json().get("sleeve") if res.status_code == 200 else None
        return sleeve if sleeve in ("long sleeve", "short sleeve", "sleeveless") else None
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        logger.info("sleeve check unavailable (%s)", type(exc).__name__)
        return None


async def _sleeve_caption(caption: str, name: str, category: str, jpeg: bytes) -> str:
    """The caption with the sleeve length: from the name, else from the photo (tops and full outfits)."""
    if category not in ("upper", "dress"):
        return caption
    named = imaging.sleeve_from_name(name)
    if named:  # the brand's own word, in IDM-VTON's vocabulary
        return imaging.canonical_sleeve(caption, named)
    if "sleeve" in caption.lower():  # the name mentions sleeves but not clearly: leave it
        return caption
    return imaging.with_sleeve(caption, await _garment_sleeve(jpeg))


# Eastern outfits stores often file as a top although the photo shows the whole outfit (23 Nov 2026:
# 456 men's suits, sherwanis and waistcoat sets were "upper", so a try-on changed only the top and
# the user's jeans stayed under a sherwani).
_EASTERN_LOOK = re.compile(
    r"\b(kurta|kurti|kameez|shalwar|shalwaar|shawlar|salwar|sherwani|prince\s*coat|achkan|jamawar|"
    r"waist\s*coat|pajama|pyjama|trouser\s*suit|\d\s*-?\s*(pc|pcs|piece)|(two|three)\s*piece|suit|"
    r"gharara|sharara|lehenga|lehnga|palazzo|anarkali|peshwas)\b", re.I)
FULL_LOOK_NOTE = ("Shown as the full look in the store's photo, with the pieces worn with it. "
                  "Check the store page for what is included.")


def full_look(product: ScrapedProduct, model_photo: bool) -> bool:
    """Try on the whole outfit of the store photo: an Eastern outfit filed as a top, when the only
    usable photo shows it worn by a model (then the photo IS the look the shopper picked)."""
    text = f"{product.name} {product.category or ''}"
    return product.tryon_category == "upper" and model_photo and bool(_EASTERN_LOOK.search(text))


async def _catalog_garment(product: ScrapedProduct) -> _Garment:
    img, url, alone = await _garment(product)
    jpeg = imaging.to_jpeg(imaging.frame_garment(img))
    category = product.tryon_category or "upper"
    note = None
    if full_look(product, not alone):
        category, note = "dress", FULL_LOOK_NOTE
    caption = await _sleeve_caption(imaging.garment_caption(product.name, product.category), product.name,
                                    category, jpeg)
    cover_legs = category == "dress" and person_keep.has_bottom(f"{product.name} {product.category or ''}")
    if cover_legs:  # the lower piece's cut, in words the model knows (a gharara isn't straight trousers)
        caption = person_keep.bottom_caption(caption, person_keep.bottom_type(f"{product.name} {product.category or ''}"))
    return _Garment(item_id=product.product_id, category=category, jpeg=jpeg, ref=url, caption=caption, note=note,
                    cover_legs=cover_legs)


_CATEGORY_WORDS = {"upper": "top", "lower": "trousers", "dress": "dress"}


def _custom_garment(body: TryOnJobRequest) -> _Garment:
    """The user's own clothes photo: checked and cleaned like the person photos
    (metadata stripped), never stored, only sent to the GPU."""
    g = body.garment
    assert g is not None  # the request validator guarantees one garment source
    img = imaging.decode_photo(g.image_base64, max_bytes=settings.cv_max_image_bytes, angle="garment",
                               min_side=imaging.MIN_GARMENT_SIDE)
    jpeg = imaging.to_jpeg(imaging.frame_garment(img))
    digest = hashlib.sha256(jpeg).hexdigest()
    caption = imaging.garment_caption(g.name or "", _CATEGORY_WORDS[g.category])
    cover_legs = g.category == "dress" and person_keep.has_bottom(g.name or "")
    if cover_legs:
        caption = person_keep.bottom_caption(caption, person_keep.bottom_type(g.name or ""))
    return _Garment(item_id=f"custom:{digest[:16]}", category=g.category, jpeg=jpeg, ref=digest, caption=caption,
                    cover_legs=cover_legs)


_USER_ID = re.compile(r"^[0-9a-fA-F-]{8,64}$")


async def _body_measurements(user_id: str) -> dict[str, float] | None:
    """The user's chest/waist/hip (cm) from their own profile; None = couldn't read it."""
    if not _USER_ID.match(user_id):  # the id goes into a database filter
        return None
    try:
        rows = await service_select(_http(), "profiles", {"select": "chest_cm,waist_cm,hip_cm", "id": f"eq.{user_id}"})
    except AppError as exc:
        logger.warning("couldn't read the profile measurements: %s", exc.code)
        return None
    return clean_body(rows[0]) if rows else {}


# profile gender (as the app stores it) -> the catalog's product gender
_WEARS = {"male": "men", "man": "men", "men": "men", "female": "women", "woman": "women", "women": "women"}


async def _profile_wears(user_id: str) -> str | None:
    """"men" / "women" from the user's own profile; None when it isn't set (or
    is "non-binary" / "prefer not to say"), in which case nothing is blocked."""
    if not _USER_ID.match(user_id):
        return None
    try:
        rows = await service_select(_http(), "profiles", {"select": "gender", "id": f"eq.{user_id}"})
    except AppError as exc:
        logger.warning("couldn't read the profile gender: %s", exc.code)
        return None
    gender = str((rows[0] or {}).get("gender") or "").strip().lower() if rows else ""
    return _WEARS.get(gender)


async def _gender_verdict(jpeg: bytes, kind: str, photo: bytes | None = None) -> str | None:
    """The recommendation service's confident answer ("men"/"women" for a garment,
    "man"/"woman" for a face), or None: not sure, model missing, or service down.
    For a face, `photo` is the whole photo it came from (a second opinion)."""
    payload = {"image_base64": base64.b64encode(jpeg).decode(), "kind": kind}
    if photo is not None:
        payload["photo_base64"] = base64.b64encode(photo).decode()
    try:
        res = await _http().post(f"{settings.recommendation_url.rstrip('/')}/gender/check", timeout=30.0,
                                 json=payload)
        if res.status_code != 200:
            logger.info("gender check unavailable (HTTP %s); skipped", res.status_code)
            return None
        data = res.json()
        return data.get("label") if isinstance(data, dict) and data.get("available") else None
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("gender check unavailable (%s); skipped", type(exc).__name__)
        return None


def _head_jpeg(person_jpeg: bytes, verdict: dict | None) -> bytes | None:
    """The head of the person in the (front) photo, from the HRNet keypoints."""
    if not verdict or not verdict.get("keypoints"):
        return None
    try:
        img = Image.open(io.BytesIO(person_jpeg))
        img.load()
    except OSError:
        return None
    head = crop_head(img.convert("RGB"), verdict["keypoints"])
    return imaging.to_jpeg(head) if head is not None else None


_WEARER = {"man": "men", "woman": "women"}


async def _check_wearer(user_id: str, product: ScrapedProduct | None, own: _Garment | None,
                        persons: list[tuple[str, bytes]], person_checks: dict[str, dict]) -> None:
    """Menswear is tried on men and womenswear on women (18 Nov 2026: a women's
    outfit was put on a man's photo).

    * The garment: a catalog product's gender comes from its brand's feed; the
      user's own clothes photo is judged by the garment model. Unisex, or a
      model that isn't sure, never blocks.
    * The wearer: the face in the front photo when the face model is sure AND
      the whole photo agrees (the photo is who will wear it), otherwise the
      profile's gender, otherwise nobody is blocked.
    Only confident answers count (each model keeps them >= 97 % right on held-out data)."""
    front = next(((a, j) for a, j in persons if a == "front"), persons[0])
    head = _head_jpeg(front[1], person_checks.get(front[0]))
    garment_task = _gender_verdict(own.jpeg, "garment") if own is not None else None
    face_task = _gender_verdict(head, "face", front[1]) if head is not None else None
    garment_label, face_label = await asyncio.gather(
        garment_task if garment_task is not None else _none(), face_task if face_task is not None else _none())

    if product is not None:
        clothes = product.gender if product.gender in ("men", "women") else None
    else:
        clothes = garment_label if garment_label in ("men", "women") else None
    if clothes is None:
        return
    wearer, source = _WEARER.get(face_label or ""), "photo"
    if wearer is None:
        wearer, source = await _profile_wears(user_id), "profile"
    if wearer is None or wearer == clothes:
        return
    item = ("a women's outfit" if clothes == "women" else "a men's outfit") if product is not None else \
        ("women's clothing" if clothes == "women" else "men's clothing")
    other = "men's" if wearer == "men" else "women's"
    if source == "photo":
        who = "a man" if wearer == "men" else "a woman"
        message = (f"This looks like {item} and the person in your photo looks like {who}, so it isn't tried on. "
                   f"Choose something from the {other} collection, or use a photo of the person who will wear it.")
    else:
        you = "male" if wearer == "men" else "female"
        message = (f"This is {item} and your profile is set to {you}, so it isn't tried on your photo. "
                   f"Pick something from the {other} collection instead.")
    raise _unavailable("gender", message)


async def _none() -> None:
    return None


def _fit_out(status: str, fit) -> TryOnFit:
    return TryOnFit(status=status, basis=fit.basis, size=fit.recommended_size, note=fit.note)


async def _estimated_size(user_id: str) -> str | None:
    """The user's standard size (XS..4XL), worked out exactly as for their recommendations
    (shared/size_estimate.standard_size: the size they buy, else their measurements), so a product
    Home shows in their size is never refused here as sold out in another; None with nothing to go on."""
    if not _USER_ID.match(user_id):
        return None
    try:
        rows = await service_select(_http(), "profiles", {
            "select": "gender,usual_size,chest_cm,waist_cm,hip_cm,height_cm,weight_kg", "id": f"eq.{user_id}"})
    except AppError as exc:
        logger.warning("couldn't read the profile for the size: %s", exc.code)
        return None
    if not rows:
        return None
    r = rows[0]

    def num(key: str) -> float | None:
        try:
            v = float(r.get(key)) if r.get(key) is not None else None
        except (TypeError, ValueError):
            return None
        return v if v and v > 0 else None

    return standard_size(r.get("gender"), r.get("usual_size"), num("chest_cm"), num("waist_cm"), num("hip_cm"),
                         num("height_cm"), num("weight_kg"))


def _sold_out_in_size(product: ScrapedProduct, size: str) -> bool:
    """The product is made in this size, but none is in stock right now. Labels are read
    as sizes ("L (14)", "X-Large", "S-M"), not compared as text."""
    def read(label: str) -> set[str]:
        return letter_sizes(label) or {same_size(label)}

    wanted = read(size)
    made = {x for s in (product.all_sizes or product.sizes) for x in read(s)}
    in_stock = {x for s in product.sizes for x in read(s)}
    return bool(wanted & made) and not wanted & in_stock


async def _check_fit(user_id: str, product: ScrapedProduct | None, own: CustomGarment | None,
                     chosen_size: str | None = None) -> TryOnFit:
    """SFR-025 / SFR-027, before any GPU work, as the SRDS (2.3.6) and the report's decision table
    (3.4, TC-17) say (23 Nov 2026, the user's call): a store item is tried on only when it is
    available in the user's size. Refused, with the reason and the alternatives: the size is sold
    out, the item is not made in it, or even its largest size is too small for the body. When the
    size can't be checked (waist or collar sizes, no size list) the try-on runs with a warning
    (user's choice). The user's own clothes are never refused: their fit is reported.
    `chosen_size` (2 Dec 2026): the size the product card showed, i.e. the size the user searched in
    (asked for in the chat, else their profile size). It is the size checked here, so the try-on never
    refuses a product in another size than the one it was recommended in (the user's report: the chat
    showed XL products, the try-on called them "not available in 3XL", the size from the profile)."""
    body = await _body_measurements(user_id)
    if product is not None:
        fit = size_fit(product, None, body or {})
        if fit.basis != "size_chart" and any(letter_sizes(s) for s in (product.all_sizes or product.sizes)):
            # no chart: the size the card showed, else the one the body scan / profile gives
            letters = letter_sizes(chosen_size or "")  # a label covering two ("S-M") counts as the larger
            chosen = max(letters, key=LETTER_ORDER.index) if letters else None
            letter = chosen or await _estimated_size(user_id)
            if letter:
                fit = size_fit(product, letter, body or {})
        size = fit.recommended_size
        if fit.compatible is False:
            shop = brand_name(product.retailer)
            after = ("You can still look at its photos, open it on the store, or pick something similar "
                     "that's in stock in your size.")
            if size and _sold_out_in_size(product, size) or (fit.basis == "size_chart" and size):
                raise _unavailable("size_sold_out",
                                   f"Your size ({size}) is sold out at {shop} right now, so this can't be "
                                   f"tried on. {after}")
            if fit.basis == "size_chart":
                numbers = fit.note.split(": ", 1)[1] if ": " in fit.note else ""
                raise _unavailable("size_too_small",
                                   f"Not available in your size: even the largest size at {shop} is smaller "
                                   f"than your measurements{f' ({numbers})' if numbers else ''}, so this can't be "
                                   f"tried on. {after}")
            made = ", ".join(product.all_sizes or product.sizes) or "other sizes"
            raise _unavailable("size_not_made",
                               f"Not available in your size ({size}): {shop} makes this in {made} only, so it "
                               f"can't be tried on. {after}")
        if fit.verdict in ("fits", "small", "big"):
            return _fit_out(fit.verdict, fit)
        note = ("We couldn't confirm your size for this item (it isn't sold in letter sizes or has no size "
                "list): check the store's size chart before buying.") if fit.basis == "unknown" and body else (
            fit.note or "We couldn't check the fit: add your measurements in your profile.")
        if body is None:
            note = "We couldn't check the fit right now."
        return TryOnFit(status="unknown", basis="unknown", note=note)

    assert own is not None
    widths = {k: v for k, v in (("chest_cm", own.chest_width_cm), ("waist_cm", own.waist_width_cm)) if v}
    if body is None:
        return TryOnFit(status="unknown", basis="unknown",
                        note="We couldn't read your measurements, so the size isn't checked.")
    try:
        fit = own_garment_fit(own.category, widths, body)
    except ValueError as exc:
        # a missing tape measurement: still try it on, just say the size is unchecked
        return TryOnFit(status="unknown", basis="measurements", note=str(exc))
    return _fit_out(fit.verdict, fit)


# The clothes photo must show clothing of the chosen kind (FashionCLIP, recommendation service).
NOT_CLOTHING_MIN = 0.6  # "shoes / bag / not clothing" at least this likely -> refused
MISMATCH_MAX_CHOSEN = 0.15  # the chosen kind this unlikely ...
MISMATCH_MIN_OTHER = 0.6  # ... and another kind this likely -> refused, with a suggestion
_KIND_WORDS = {"upper": "a top", "lower": "a bottom (trousers, jeans, skirt)", "dress": "a full outfit or dress"}


async def _classify_garment(jpeg: bytes) -> dict[str, float] | None:
    try:
        res = await _http().post(f"{settings.recommendation_url.rstrip('/')}/garment/check", timeout=30.0,
                                 json={"image_base64": base64.b64encode(jpeg).decode()})
        if res.status_code != 200:
            logger.info("garment check unavailable (HTTP %s); skipped", res.status_code)
            return None
        scores = res.json().get("scores")
        return scores if isinstance(scores, dict) else None
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("garment check unavailable (%s); skipped", type(exc).__name__)
        return None


async def _check_garment_photo(garment: _Garment) -> None:
    """Refuse a photo that isn't clothing, or clearly another kind than chosen.
    If the checker is down the try-on still runs (the GPU checks the person)."""
    scores = await _classify_garment(garment.jpeg)
    if not scores:
        return
    if scores.get("other", 0.0) >= NOT_CLOTHING_MIN:
        raise AppError(422, "NOT_CLOTHING", "This photo doesn't look like clothing. Please use a clear photo of one "
                                            "top, bottom or outfit.", {"angle": "garment"})
    kinds = {k: scores.get(k, 0.0) for k in _KIND_WORDS}
    best = max(kinds, key=kinds.__getitem__)
    if best != garment.category and kinds[garment.category] < MISMATCH_MAX_CHOSEN and kinds[best] >= MISMATCH_MIN_OTHER:
        raise AppError(422, "GARMENT_MISMATCH",
                       f"This looks like {_KIND_WORDS[best]}, not {_KIND_WORDS[garment.category]}. "
                       "Please choose the right type.", {"angle": "garment", "suggested": best})


PERSON_CODES = {"NO_PERSON", "MULTIPLE_PEOPLE", "POSE_NOT_UPRIGHT", "PERSON_TOO_SMALL", "BODY_CUT_OFF"}


async def _person_verdict(angle: str, person_jpeg: bytes, category: str) -> dict | None:
    """HRNet photo check in the CV service; None if it can't be reached."""
    try:
        res = await _http().post(f"{settings.cv_analysis_url.rstrip('/')}/pose/check", timeout=30.0,
                                 json={"image_base64": base64.b64encode(person_jpeg).decode(), "category": category,
                                       "angle": angle})
        if res.status_code != 200:
            logger.info("person check unavailable (HTTP %s); skipped", res.status_code)
            return None
        verdict = res.json()
        return verdict if isinstance(verdict, dict) else None
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("person check unavailable (%s); skipped", type(exc).__name__)
        return None


async def _check_person_photos(persons: list[tuple[str, bytes]], category: str) -> dict[str, dict]:
    """Every photo shows one upright person with the body parts this garment
    needs (HRNet), before any paid GPU work. If the checker is down the try-on
    still runs: the GPU step checks the person too."""
    verdicts = await asyncio.gather(*(_person_verdict(angle, jpeg, category) for angle, jpeg in persons))
    for (angle, _), verdict in zip(persons, verdicts):
        if verdict and verdict.get("ok") is False and verdict.get("code") in PERSON_CODES:
            raise AppError(422, verdict["code"], str(verdict.get("message") or "Please retake this photo."),
                           {"angle": angle})
    return {angle: v for (angle, _), v in zip(persons, verdicts) if v}


def _check_legs(garment: _Garment, person_checks: dict[str, dict], checked_as: str = "upper") -> str | None:
    """A full outfit needs the legs in the photo (24 Nov 2026: a suit with a gharara tried on a photo
    ending at the thighs came out as the kameez alone). The photos were checked against the store's
    category, and an Eastern suit filed as a top only becomes a full outfit once its photo is read
    (full_look), so the knees are checked again here. No knees and no ankles: refused, as the photo
    check does for a full outfit. Knees but no ankles: tried on, and the user is told why the trousers
    stop where the photo ends."""
    if garment.category != "dress":
        return None
    short = []
    for angle, verdict in person_checks.items():
        names = {k.get("name") for k in verdict.get("keypoints") or [] if isinstance(k, dict)}
        if not names:
            continue  # the check couldn't see the body: the GPU step decides
        knees = bool(names & {"left_knee", "right_knee"})
        ankles = bool(names & {"left_ankle", "right_ankle"})
        if not knees and not ankles and checked_as != "dress":  # as "dress" the photo check refused it already
            what = "the shalwar or trousers" if garment.cover_legs else "its lower half"
            raise AppError(422, "BODY_CUT_OFF",
                           f"This is a full outfit, and your {angle} photo ends above the knees, so {what} "
                           "can't be shown. Step back so you're in the photo from head to feet.", {"angle": angle})
        if knees and not ankles:
            short.append(angle)
    if not short:
        return None
    if len(short) > 1:
        which = f"Your {', '.join(short)} photos end"
    else:
        which = "Your photo ends" if len(person_checks) == 1 else f"Your {short[0]} photo ends"
    return (f"{which} above the ankles, so the outfit is shown only down to there. "
            "For the whole suit, use a photo from head to feet.")


async def _stored(path: str) -> str | None:
    """Signed URL if the object exists, else None."""
    try:
        return await storage_signed_url(_http(), settings.storage_bucket_tryon, path)
    except AppError:
        return None


def _status(views: list[_View]) -> str:
    states = {v.status for v in views}
    if states & {"queued", "running"}:
        return "running"
    if states == {"done"}:
        return "done"
    if "done" in states:
        return "partial"
    return "failed"


def _estimate(n_views: int, category: str = "upper") -> int:
    # Two GPU containers work in parallel; the first request also warms one up. A suit or dress is
    # drawn twice (the full length, then the top again close up for its collar and buttons): about
    # twice as long (22 Nov 2026: ~31 s for a tee, ~55-65 s for a kurta suit, on a warm A10G).
    per_view = settings.tryon_seconds_per_view * (2 if category == "dress" else 1)
    return math.ceil(n_views / 2) * per_view + 60


async def _view_results(job: _Job) -> list[TryOnViewResult]:
    out = []
    for v in job.views:
        url = await _stored(v.storage_path) if v.status == "done" and v.storage_path else None
        fitting = await _stored(v.fitting_path) if v.fitting_path else None
        out.append(TryOnViewResult(angle=v.angle, status=v.status, image_url=url, storage_path=v.storage_path,
                                   error_code=v.error_code, message=v.message, cached=v.cached,
                                   fitting_url=fitting, fitting_path=v.fitting_path if fitting else None,
                                   notes=[ACCURACY_NOTES[c] for c in [*v.photo_notes, *v.notes]
                                          if c in ACCURACY_NOTES]))
    return out


def _fitting_jpeg(person_jpeg: bytes, garment: _Garment, keypoints: list[dict]) -> bytes | None:
    """The cloth-warping preview (warping.py) as JPEG; None when it can't be made. CPU only.
    Only for a studio garment photo: a photo with a model in it would warp the model too."""
    garment_img = Image.open(io.BytesIO(garment.jpeg)).convert("RGB")
    if not imaging.plain_backdrop(garment_img):
        return None
    person = Image.open(io.BytesIO(person_jpeg)).convert("RGB")
    preview = warping.fitting_preview(person, garment_img, keypoints, garment.category, garment.caption)
    return imaging.to_jpeg(preview, quality=88) if preview is not None else None


async def _make_fitting(user_id: str, view: _View, person_jpeg: bytes, garment: _Garment,
                        keypoints: list[dict]) -> None:
    """Fitting preview for one view, in the background; never affects the try-on itself."""
    path = f"{user_id}/{view.cache_key}_fit.jpg"
    try:
        if await _stored(path):  # made for an earlier, identical try-on
            view.fitting_path = path
            return
        jpeg = await run_in_threadpool(_fitting_jpeg, person_jpeg, garment, keypoints)
        if jpeg is None:
            return
        await storage_upload(_http(), settings.storage_bucket_tryon, path, jpeg, "image/jpeg")
        view.fitting_path = path
    except Exception as exc:  # noqa: BLE001 - a preview must never break the try-on
        logger.info("fitting preview skipped for %s (%s)", view.angle, type(exc).__name__)


async def _job_response(job: _Job) -> TryOnJob:
    return TryOnJob(
        job_id=job.job_id, status=_status(job.views), product_id=job.product_id, category=job.category,
        fit=job.fit, views=await _view_results(job), mode=job.mode, model_version=job.model_version,
        elapsed_seconds=round(time.time() - job.started, 1), estimated_seconds=_estimate(len(job.views), job.category),
        note=job.note, details=job.details, accuracy_notes=_accuracy_notes(job.views),
    )


_TRIED_AS = {"upper": "top", "lower": "bottoms", "dress": "full outfit"}


def _details(product: ScrapedProduct | None, own: CustomGarment | None, garment: _Garment,
             fit: TryOnFit) -> TryOnDetails:
    """What was tried on, as what, and the size: shown with the result (24 Nov 2026)."""
    if product is not None:
        name, kind = product.name, subcategory_of(product.name, product.category)
    else:
        name = (own.name if own is not None and own.name else "Your own clothes")
        kind = subcategory_of(name) if own is not None and own.name else None
    checked = fit.status in ("fits", "small", "big") and fit.size is not None
    return TryOnDetails(garment=name, garment_type=kind.replace("-", " ") if kind else None,
                        tried_as=_TRIED_AS[garment.category], your_size=fit.size,
                        size_in_stock=True if checked and product is not None else None)


_known_notes: dict[str, list[str]] = {}  # cache_key -> accuracy note codes (this process)
_NOTES_TAG = b"smartfit-notes:"


def with_notes(jpeg: bytes, notes: list[str]) -> bytes:
    """The result JPEG with its accuracy note codes in a comment block right after the start marker,
    so a reused result still has them (the bucket takes images only; viewers ignore comments)."""
    text = _NOTES_TAG + json.dumps(notes).encode()
    if not notes or not jpeg.startswith(b"\xff\xd8") or len(text) > 60000:
        return jpeg
    at = 2
    if jpeg[2:4] == b"\xff\xe0":  # JFIF's own header stays first
        at = 4 + int.from_bytes(jpeg[4:6], "big")
    return jpeg[:at] + b"\xff\xfe" + (len(text) + 2).to_bytes(2, "big") + text + jpeg[at:]


def notes_in(head: bytes) -> list[str]:
    """The note codes with_notes wrote, from the first bytes of the JPEG; [] when there are none."""
    i = head.find(_NOTES_TAG)
    if i < 4 or head[i - 4:i - 2] != b"\xff\xfe":
        return []
    end = i - 2 + int.from_bytes(head[i - 2:i], "big")
    try:
        notes = json.loads(head[i + len(_NOTES_TAG):end])
    except ValueError:
        return []
    return [n for n in notes if isinstance(n, str)] if isinstance(notes, list) else []


async def _load_notes(path: str, key: str) -> list[str]:
    """A reused result's notes: from this process, else from the first 2 KB of the stored JPEG."""
    if key in _known_notes:
        return _known_notes[key]
    url = await _stored(path)
    if not url:
        return []
    try:
        res = await _http().get(url, timeout=10.0, headers={"Range": "bytes=0-2047"})
        notes = notes_in(res.content[:4096]) if res.status_code in (200, 206) else []
    except httpx.HTTPError:
        return []
    _known_notes[key] = notes
    return notes


def _forget_old_jobs() -> None:
    cutoff = time.time() - settings.tryon_job_ttl_seconds
    for job_id in [j for j, job in _jobs.items() if job.started < cutoff]:
        _jobs.pop(job_id, None)


_FRIENDLY = {
    "NO_PERSON": "We couldn't find your whole body in the {angle} photo. Stand back so you're visible "
                 "from head to knees, in good light, and try again.",
    "GPU_ERROR": "The try-on generator had a problem with the {angle} photo. Please try again.",
}


def _apply(view: _View, outcome: ViewOutcome) -> None:
    if outcome.state == "failed":
        view.status = "failed"
        view.error_code = outcome.error_code or "GPU_ERROR"
        template = _FRIENDLY.get(view.error_code)
        view.message = template.format(angle=view.angle) if template else (outcome.message or _FRIENDLY["GPU_ERROR"].format(angle=view.angle))


# ── endpoints ────────────────────────────────────────────────────────────────


@app.post("/tryon", status_code=202, response_model=TryOnJob,
          responses={401: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope},
                     429: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}})
async def start_try_on(body: TryOnJobRequest, x_user_id: str | None = Header(None)) -> TryOnJob:
    user_id = _require_user(x_user_id)
    _forget_old_jobs()

    angles = [v.angle for v in body.views]
    if len(set(angles)) != len(angles):
        raise AppError(422, "VALIDATION_ERROR", "Each side (front, right, back, left) can only be used once.")
    if "front" not in angles:
        raise AppError(422, "VALIDATION_ERROR", "A front photo is needed for the try-on.")

    product: ScrapedProduct | None = None
    if body.product_id is not None:
        product = await _find_product(body.product_id)
        if product.tryon_category is None:
            raise _unavailable("not_supported", "Try-on isn't available for this item (unstitched fabric or an "
                                                "accessory). You can still see its photos and view it on the store.")

    # SFR-025: a garment that doesn't fit the user is never tried on. Checked
    # here on the server, from the user's own profile measurements.
    fit = await _check_fit(user_id, product, body.garment, body.size)

    runner = _require_runner()
    if any(j.active and j.user_id == user_id for j in _jobs.values()):
        raise AppError(429, "TRYON_IN_PROGRESS", "You already have a try-on in progress. Please wait for it to finish.",
                       headers={"Retry-After": "20"})
    if sum(1 for j in _jobs.values() if j.active) >= max(1, settings.max_concurrent_tryon_jobs):
        raise AppError(429, "TRYON_BUSY", "The try-on studio is busy right now. Please try again in a minute.",
                       headers={"Retry-After": "60"})

    # Validate every photo before any GPU work (rules.md §5, spec §8.3).
    persons = []
    full_jpegs: dict[str, bytes] = {}  # each view at full resolution, for the result
    photo_notes: dict[str, list[str]] = {}  # dim / soft / washed-out photos: tried on, with a note
    for v in sorted(body.views, key=lambda v: VIEW_ORDER.index(v.angle)):
        img = imaging.decode_photo(v.image_base64, max_bytes=settings.cv_max_image_bytes, angle=v.angle, person=True)
        refused, photo_notes[v.angle] = imaging.photo_quality(img)
        if refused:
            raise AppError(422, refused, imaging.QUALITY_MESSAGES[refused].format(angle=v.angle), {"angle": v.angle})
        persons.append((v.angle, imaging.to_jpeg(imaging.frame_person(img))))
        full_jpegs[v.angle] = imaging.to_jpeg(imaging.frame_person(img, imaging.full_size(img)), quality=94)
    category = product.tryon_category if product is not None else body.garment.category  # type: ignore[union-attr]
    person_checks = await _check_person_photos(persons, category)
    own = _custom_garment(body) if product is None else None
    # menswear on men, womenswear on women: before the garment photo is fetched or any GPU work
    await _check_wearer(user_id, product, own, persons, person_checks)

    if product is not None:
        garment = await _catalog_garment(product)
    else:
        garment = own  # type: ignore[assignment]
        await _check_garment_photo(garment)
        garment.caption = await _sleeve_caption(garment.caption, body.garment.name or "",  # type: ignore[union-attr]
                                                garment.category, garment.jpeg)
    legs_note = _check_legs(garment, person_checks, category)
    use_lora = _lora_for(garment.category)
    version = _model_version(use_lora)

    note = " ".join(n for n in (getattr(garment, "note", None), legs_note) if n) or None
    job = _Job(job_id=uuid.uuid4().hex, user_id=user_id, product_id=garment.item_id,
               category=garment.category, model_version=version, mode=runner.mode, started=time.time(), views=[],
               fit=fit, photos=full_jpegs, garment_jpeg=garment.jpeg, caption=garment.caption, note=note,
               details=_details(product, body.garment, garment, fit))
    to_submit: list[tuple[_View, ViewTask]] = []
    for angle, person_jpeg in persons:
        key = _cache_key(person_jpeg, garment.item_id, garment.ref, version, runner.mode,
                         garment.caption + (" |legs" if garment.cover_legs else ""))
        view = _View(angle=angle, cache_key=key, photo_notes=photo_notes.get(angle, []))
        path = f"{user_id}/{key}.jpg"
        if _known_results.get(key) == path or await _stored(path):
            view.status, view.storage_path, view.cached = "done", path, True
            _known_results[key] = path
            view.notes = await _load_notes(path, key)
        else:
            view.task = ViewTask(person_jpeg=person_jpeg, garment_jpeg=garment.jpeg,
                                 category=IDM_CATEGORY[garment.category], caption=garment.caption,
                                 use_lora=use_lora, seed=settings.tryon_seed, steps=settings.tryon_steps,
                                 angle=angle, person_full_jpeg=full_jpegs.get(angle),
                                 cover_legs=garment.cover_legs)
            to_submit.append((view, view.task))
        job.views.append(view)

    async def submit(view: _View, task: ViewTask) -> None:
        try:
            view.call_id = await run_in_threadpool(runner.submit, task)
            view.status = "running"
        except Exception as exc:  # noqa: BLE001
            logger.warning("try-on submit failed: %s", type(exc).__name__)
            _apply(view, ViewOutcome("failed", error_code="GPU_ERROR"))

    # a 360° try-on's four views go to the GPU together (one at a time took up to ~20 s)
    await asyncio.gather(*(submit(v, t) for v, t in to_submit))
    # the cloth-warping previews, on the CPU while the GPU works (from the photo check's body points)
    for view, (_, person_jpeg) in zip(job.views, persons, strict=True):
        keypoints = (person_checks.get(view.angle) or {}).get("keypoints") or []
        if keypoints:
            job.tasks.append(asyncio.create_task(_make_fitting(user_id, view, person_jpeg, garment, keypoints)))

    _jobs[job.job_id] = job
    logger.info("try-on job %s: %d view(s), %s, %s", job.job_id, len(job.views), version, runner.mode)
    return await _job_response(job)


# ── Saved try-ons (29 Nov 2026) ────────────────────────────────────────────────────────────────
# The user's list lives next to their results in the private bucket (<user>/saved/index.json), so it
# needs no table and goes with the account when it is deleted (its whole folder is removed).
_saved_locks: dict[str, asyncio.Lock] = {}
_ANGLES = {"front", "right", "back", "left"}


def _own_path(user_id: str, path: str) -> bool:
    return path.startswith(f"{user_id}/") and ".." not in path and "/saved/" not in path


async def _read_saved(user_id: str) -> list[dict]:
    raw = await storage_download(_http(), settings.storage_bucket_tryon, f"{user_id}/saved/index.json")
    if not raw:
        return []
    try:
        items = json.loads(raw)
        return items if isinstance(items, list) else []
    except ValueError:
        return []


async def _write_saved(user_id: str, items: list[dict]) -> None:
    await storage_upload(_http(), settings.storage_bucket_tryon, f"{user_id}/saved/index.json",
                         json.dumps(items).encode(), "application/json")


@app.get("/tryon/saved", response_model=SavedTryOnList, responses={401: {"model": ErrorEnvelope}})
async def list_saved(x_user_id: str | None = Header(None)) -> SavedTryOnList:
    """The user's saved try-ons, newest first."""
    user_id = _require_user(x_user_id)
    return SavedTryOnList(items=[SavedTryOn(**i) for i in await _read_saved(user_id)])


@app.post("/tryon/saved", response_model=SavedTryOn, status_code=201,
          responses={401: {"model": ErrorEnvelope}, 422: {"model": ErrorEnvelope}})
async def save_try_on(body: SaveTryOnRequest, x_user_id: str | None = Header(None)) -> SavedTryOn:
    """Keep a try-on in the account: a store product or the user's own clothes. Only images in the
    user's own folder can be saved; saving the same images again updates the entry."""
    user_id = _require_user(x_user_id)
    if not set(body.paths) <= _ANGLES or not all(_own_path(user_id, p) for p in body.paths.values()):
        raise AppError(422, "VALIDATION_ERROR", "These try-on images can't be saved.")
    async with _saved_locks.setdefault(user_id, asyncio.Lock()):
        items = await _read_saved(user_id)
        same = next((i for i in items if i.get("paths") == body.paths), None)
        entry_id = same["id"] if same else uuid.uuid4().hex[:12]
        garment_path = same.get("garment_path") if same else None
        job = _jobs.get(body.job_id or "")
        if job is not None and job.user_id == user_id and job.garment_jpeg and garment_path is None:
            garment_path = f"{user_id}/saved/{entry_id}_garment.jpg"
            try:  # the clothes photo, for the card (own clothes have no store picture)
                await storage_upload(_http(), settings.storage_bucket_tryon, garment_path, job.garment_jpeg,
                                     "image/jpeg")
            except AppError:
                garment_path = None
        entry = SavedTryOn(id=entry_id, title=body.title.strip(), paths=body.paths, garment_path=garment_path,
                           product=body.product, saved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        rest = [i for i in items if i.get("id") != entry_id]
        if len(rest) >= MAX_SAVED_TRYONS:
            raise AppError(422, "TOO_MANY", f"You can keep up to {MAX_SAVED_TRYONS} try-ons. Remove one first.")
        await _write_saved(user_id, [entry.model_dump(), *rest])
    return entry


@app.delete("/tryon/saved/{saved_id}", status_code=204, responses={401: {"model": ErrorEnvelope}})
async def delete_saved(saved_id: str, x_user_id: str | None = Header(None)) -> None:
    """Remove a saved try-on from the list (the images stay: the result cache may use them)."""
    user_id = _require_user(x_user_id)
    async with _saved_locks.setdefault(user_id, asyncio.Lock()):
        items = await _read_saved(user_id)
        kept = [i for i in items if i.get("id") != saved_id]
        if len(kept) != len(items):
            await _write_saved(user_id, kept)


@app.get("/tryon/{job_id}", response_model=TryOnJob,
         responses={401: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}})
async def get_try_on(job_id: str, x_user_id: str | None = Header(None)) -> TryOnJob:
    user_id = _require_user(x_user_id)
    job = _jobs.get(job_id)
    if job is None or job.user_id != user_id:  # never reveal another user's job
        raise AppError(404, "NOT_FOUND", "This try-on has expired. Please start it again.")
    runner = get_runner()
    async with job.lock:  # two polls at once must not upload twice
        for view in job.views:
            if view.status != "running" or not view.call_id:
                continue
            if runner is None:
                _apply(view, ViewOutcome("failed", error_code="GPU_ERROR"))
                continue
            outcome = await run_in_threadpool(runner.poll, view.call_id)
            if outcome.state == "failed" and view.first is not None:
                # the second try failed: the first picture is still shown, with its findings
                outcome = ViewOutcome("done", image_jpeg=view.first[0], notes=view.first[1])
                view.first = None
            elif outcome.state == "done" and outcome.image_jpeg:
                # NVIDIA's vision model checks the picture against the product photo (2 Dec 2026); its
                # findings travel with the picture's own notes, so a cached result keeps them
                problems = await ai_review.review(_http(), job.garment_jpeg, outcome.image_jpeg)
                notes = [*outcome.notes, *problems]
                if problems and not view.retried and view.task is not None and settings.tryon_ai_retry:
                    try:
                        view.call_id = await run_in_threadpool(
                            runner.submit, replace(view.task, seed=view.task.seed + RETRY_SEED_STEP))
                        view.retried, view.first = True, (outcome.image_jpeg, notes, len(problems))
                        logger.info("try-on %s redrawn once: the check found %s", view.cache_key[:12], problems)
                        continue  # still running: the next poll gets the second picture
                    except Exception as exc:  # noqa: BLE001 - no retry, the first picture is shown
                        logger.warning("try-on retry submit failed: %s", type(exc).__name__)
                if view.first is not None:
                    if view.first[2] < len(problems):  # the first try was better
                        outcome = ViewOutcome("done", image_jpeg=view.first[0], notes=view.first[1])
                        notes = view.first[1]
                    view.first = None
                outcome.notes = notes
            if outcome.state == "done" and outcome.image_jpeg:
                path = f"{user_id}/{view.cache_key}.jpg"
                try:
                    await storage_upload(_http(), settings.storage_bucket_tryon, path,
                                         with_notes(outcome.image_jpeg, outcome.notes), "image/jpeg")
                except AppError as exc:
                    logger.warning("try-on upload failed: %s", exc.message)
                    view.status, view.error_code = "failed", "STORAGE_ERROR"
                    view.message = "Your try-on was made but couldn't be saved. Please try again."
                    continue
                view.status, view.storage_path = "done", path
                _known_results[view.cache_key] = path
                view.notes = _known_notes[view.cache_key] = outcome.notes
            else:
                _apply(view, outcome)
    return await _job_response(job)


@app.post("/tryon/sign", response_model=SignResponse, responses={401: {"model": ErrorEnvelope}})
async def sign_results(body: SignRequest, x_user_id: str | None = Header(None)) -> SignResponse:
    """Fresh links for try-on images saved in the wardrobe (signed URLs expire).
    Only paths in the user's own folder are signed."""
    user_id = _require_user(x_user_id)
    urls = {}
    for path in body.paths:
        if path.startswith(f"{user_id}/") and ".." not in path and not path.endswith("index.json"):
            url = await _stored(path)
            if url:
                urls[path] = url
    return SignResponse(urls=urls)


@app.post("/tryon/{job_id}/feedback", response_model=TryOnFeedbackResponse,
          responses={401: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}})
async def try_on_feedback(job_id: str, body: TryOnFeedbackRequest,
                          x_user_id: str | None = Header(None)) -> TryOnFeedbackResponse:
    """The shopper's rating of a try-on (SFR-034; learning from real users, 22 Nov 2026). Stored in
    user_feedback as product 'tryon:<id>' (one per shopper and product, the latest wins). With
    consent, the photo they used, the garment photo and the result paths are kept in their own
    private folder (`<user>/training/<job>/`, removed with the account) for the try-on retrain kit
    (lora/feedback_pack.py); without consent no photo is written."""
    user_id = _require_user(x_user_id)
    if not (settings.supabase_url and settings.supabase_service_key):
        raise AppError(503, "SERVICE_UNAVAILABLE", "Feedback storage isn't configured.")
    job = _jobs.get(job_id)
    if job is not None and job.user_id != user_id:  # never reveal another user's job
        job = None
    product_id = job.product_id if job is not None else body.product_id
    if not product_id:
        raise AppError(404, "NOT_FOUND", "This try-on has expired. Please rate it right after it's made.")
    results = [v.storage_path for v in job.views if v.status == "done" and v.storage_path] if job else []
    training = None
    if body.consent and job is not None and results and job.photos and job.garment_jpeg:
        folder = f"{user_id}/training/{job.job_id}"
        try:
            people = {}
            for angle, jpeg in job.photos.items():
                people[angle] = f"{folder}/person_{angle}.jpg"
                await storage_upload(_http(), settings.storage_bucket_tryon, people[angle], jpeg, "image/jpeg")
            await storage_upload(_http(), settings.storage_bucket_tryon, f"{folder}/garment.jpg", job.garment_jpeg,
                                 "image/jpeg")
            training = {"persons": people, "garment": f"{folder}/garment.jpg", "results": results,
                        "caption": job.caption}
        except AppError as exc:  # the rating still counts
            logger.warning("try-on training photos not saved: %s", exc.message)
    row = {
        "user_id": user_id,
        "product_id": f"tryon:{product_id}",
        "feedback_type": "rating",
        "feedback_data": {
            "kind": "tryon", "rating": body.rating, "problems": sorted(set(body.problems)),
            "comment": (body.comment or "").strip() or None, "consent": bool(training),
            "job_id": job_id, "category": job.category if job else None,
            "model_version": job.model_version if job else None, "results": results,
            "training": training, "source": "app",
        },
    }
    await service_upsert(_http(), "user_feedback", [row], "user_id,product_id,feedback_type")
    return TryOnFeedbackResponse(stored=True, training_saved=training is not None)



# ── 3D turn (2 Dec 2026, services/tryon/spin3d.py) ──────────────────────────


def _spin_folder(user_id: str, view: _View) -> str:
    return f"{user_id}/{view.cache_key}_3d"


async def _spin_response(spin: _Spin) -> Spin3DJob:
    urls: list[str] = []
    if spin.status == "done":
        signed = await asyncio.gather(*(_stored(p) for p in spin.paths))
        urls = [u for u in signed if u]
    return Spin3DJob(status=spin.status, frame_urls=urls, frame_paths=spin.paths if spin.status == "done" else [],
                     message=spin.message, elapsed_seconds=round(time.time() - spin.started, 1),
                     estimated_seconds=spin3d.ESTIMATED_SECONDS, mode=spin.mode)


def _own_job(job_id: str, user_id: str) -> _Job:
    job = _jobs.get(job_id)
    if job is None or job.user_id != user_id:  # never reveal another user's job
        raise AppError(404, "NOT_FOUND", "This try-on has expired. Please start it again.")
    return job


@app.post("/tryon/{job_id}/spin3d", response_model=Spin3DJob, status_code=202,
          responses={401: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}, 409: {"model": ErrorEnvelope},
                     503: {"model": ErrorEnvelope}})
async def start_spin3d(job_id: str, x_user_id: str | None = Header(None)) -> Spin3DJob:
    """Make the 3D turn of this try-on's front picture: one GPU run of 1-2 minutes, then GET it."""
    user_id = _require_user(x_user_id)
    job = _own_job(job_id, user_id)
    async with job.lock:
        if job.spin is not None and job.spin.status in ("running", "done"):
            return await _spin_response(job.spin)
        view = next((v for v in job.views if v.status == "done" and v.storage_path), None)
        if view is None:
            raise AppError(409, "TRYON_NOT_READY", "Wait for your try-on picture first, then make the 3D view.")
        runner = spin3d.get_spin_runner()
        if runner is None:
            raise AppError(503, "SPIN3D_UNAVAILABLE", "The 3D view isn't available right now. Please try later.")
        folder = _spin_folder(user_id, view)
        paths = [f"{folder}/{i:02d}.jpg" for i in range(spin3d.FRAMES)]
        if await _stored(paths[0]) and await _stored(paths[-1]):  # made before for this exact try-on
            job.spin = _Spin("done", time.time(), paths=paths, mode=runner.mode)
            return await _spin_response(job.spin)
        picture = await storage_download(_http(), settings.storage_bucket_tryon, view.storage_path)
        if not picture:
            raise AppError(409, "TRYON_NOT_READY", "Your try-on picture couldn't be read. Please try again.")
        call_id = await run_in_threadpool(runner.submit, picture)
        job.spin = _Spin("running", time.time(), call_id=call_id, mode=runner.mode)
        logger.info("3D turn for job %s started (%s)", job_id, runner.mode)
        return await _spin_response(job.spin)


@app.get("/tryon/{job_id}/spin3d", response_model=Spin3DJob,
         responses={401: {"model": ErrorEnvelope}, 404: {"model": ErrorEnvelope}})
async def get_spin3d(job_id: str, x_user_id: str | None = Header(None)) -> Spin3DJob:
    user_id = _require_user(x_user_id)
    job = _own_job(job_id, user_id)
    async with job.lock:  # two polls at once must not upload twice
        spin = job.spin
        if spin is None:
            raise AppError(404, "NOT_FOUND", "No 3D view was started for this try-on.")
        if spin.status == "running" and spin.call_id:
            runner = spin3d.get_spin_runner()
            outcome = (await run_in_threadpool(runner.poll, spin.call_id) if runner is not None
                       else spin3d.SpinOutcome("failed", message="The 3D view isn't available right now."))
            if outcome.state == "done":
                view = next(v for v in job.views if v.status == "done" and v.storage_path)
                folder = _spin_folder(user_id, view)
                paths = [f"{folder}/{i:02d}.jpg" for i in range(len(outcome.frames))]
                sem = asyncio.Semaphore(6)

                async def put(path: str, data: bytes) -> None:
                    async with sem:
                        await storage_upload(_http(), settings.storage_bucket_tryon, path, data, "image/jpeg")

                try:
                    await asyncio.gather(*(put(p, f) for p, f in zip(paths, outcome.frames)))
                    spin.status, spin.paths = "done", paths
                except AppError as exc:
                    logger.warning("3D frames upload failed: %s", exc.message)
                    spin.status, spin.message = "failed", "Your 3D view was made but couldn't be saved. Please try again."
            elif outcome.state == "failed":
                spin.status, spin.message = "failed", outcome.message
        return await _spin_response(spin)
