"""Hairstyle recommendation service — SRDS SFR-029 (suggest), SFR-030 (2D
overlay preview), SFR-031 (default + alternatives), SF-UC-07. Spec §11.

POST /hairstyles/face-check   one camera frame -> is the face in the guide
                              circle, straight, sharp and well lit? (face_gate.py:
                              MediaPipe + dlib). The app auto-captures on "ready".
POST /hairstyles              the face photo -> face shape (MediaPipe face mesh)
                              + the best-suited catalog hairstyles, each rendered
                              on the user's face (overlay.py).

Photos are processed in memory and never stored: previews go back in the
response. Graceful degradation (SRDS §4.3.1): if this service is down, outfit
recommendations and try-on keep working; the app shows "hairstyles unavailable".
"""

from __future__ import annotations

import base64
from typing import Literal
import binascii
import io
import logging
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import cv2
import numpy as np
from fastapi import FastAPI
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from shared.config import settings
from shared.schemas.errors import AppError, ErrorEnvelope
from shared.schemas.hairstyle import (
    CatalogStyle,
    FaceCheckRequest,
    FaceCheckResponse,
    HairstylePreview,
    HairstyleCatalogResponse,
    HairstyleRequest,
    HairstyleResponse,
)
from shared.service_app import create_service_app
from services.hairstyle.catalog import CatalogEntry, load_catalog, load_extra_styles
from services.hairstyle.extra_styles import EXTRA_STYLES, GALLERY_LENGTH
from services.hairstyle.face_analysis import MAX_HAIR_TURN, FaceFeatures, describe, feature_fit, limits, measure
from services.hairstyle.full_body import enlarge, head_window, lay_back
from services.hairstyle.face_gate import MAX_TILT_DEG, Circle, FaceGate
from services.hairstyle.face_mesh import anchors, skin_luma
from services.hairstyle import gpu_client, lightx_client
from services.hairstyle.face_style_fit import colour_tip, shape_fit
from services.hairstyle.hair_profile import profile as hair_profile
from services.hairstyle.overlay import coverage, covers_eyes, head_crop, render, warp
from services.hairstyle.personal_fit import personal_fit
from services.hairstyle import ai_stylist
from services.hairstyle.shape_classifier import reason_text, suitability

logger = logging.getLogger("smartfit.hairstyle")

REQUIREMENTS = "SFR-029, SFR-030, SFR-031"
QWEN_MAX_TILT = 25.0  # degrees: the head's lean allowed when Qwen draws (camera guide: MAX_TILT_DEG)
MAX_SIDE = 1280  # photos are scaled down to this for the face checks and the 2D overlay
GPU_MAX_SIDE = 2400  # ... and to this for the AI preview, which keeps the hair at the photo's resolution
MIN_SIDE = 320
PREVIEW_HEIGHT = 720
FRAME_MAX_SIDE = MAX_SIDE  # live frames: full size, or the eyes are too small to judge sharpness

_faces = None  # services.cv_analysis.face.FaceDetector
_mesh = None  # services.cv_analysis.face_landmarks.FaceLandmarker
_gate: FaceGate | None = None
_hair = None  # services.hairstyle.hair_segment.HairSegmenter
_pose = None  # services.cv_analysis.pose.PoseEstimator: the head in a full-body picture
_catalog: list[CatalogEntry] = []
_extras: list[CatalogEntry] = []  # the gallery's AI-drawn styles (extra_styles.py)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    global _faces, _mesh, _gate, _hair, _pose, _catalog, _extras
    try:
        from services.cv_analysis.face import FaceDetector
        from services.cv_analysis.face_landmarks import FaceLandmarker
        from services.hairstyle.hair_segment import HairSegmenter

        _faces = FaceDetector()
        _mesh = FaceLandmarker()
        _gate = FaceGate(_faces)
        _hair = HairSegmenter()
    except Exception:
        logger.exception("Hairstyle models failed to load — the service answers 503 until fixed")
    try:  # only for hairstyles on a try-on's full-body picture; the rest works without it
        from services.cv_analysis.pose import PoseEstimator

        _pose = PoseEstimator()
    except Exception:  # noqa: BLE001
        logger.warning("Pose model not loaded: hairstyles on a full-body picture are unavailable")
    _catalog = load_catalog()
    # only the AI (Qwen) can draw the extra styles: offered while it is on
    _extras = load_extra_styles(_catalog) if (_lightx_on() or gpu_client.qwen_enabled()) else []
    try:
        yield
    finally:
        for model in (_faces, _mesh, _hair):
            if model is not None:
                model.close()
        _faces = _mesh = _gate = _hair = None


app = create_service_app(
    "hairstyle",
    "SmartFit Hairstyle Service",
    "Face-shape based hairstyle suggestions with a 2D overlay preview (SFR-029..031).",
    lifespan=lifespan,
    health_extra=lambda: {
        "implemented": True,
        "models_loaded": _gate is not None and _mesh is not None and _hair is not None,
        "full_body": _pose is not None,
        "catalog_styles": len(_catalog),
        "renderer": "ai" if (_lightx_on() or gpu_client.enabled()) else "overlay",
        "hair_engine": "lightx" if _lightx_on() else ("qwen" if gpu_client.qwen_enabled() else
                                                     ("modal" if gpu_client.enabled() else "overlay")),
        "gpu_error": gpu_client.error(),
    },
)


# ── helpers ──────────────────────────────────────────────────────────────────


def decode(image_base64: str, max_side: int = MAX_SIDE) -> np.ndarray:
    """Base64 photo -> upright BGR (the phone's EXIF rotation applied), scaled down."""
    raw = image_base64.split(",", 1)[1] if image_base64.startswith("data:") else image_base64
    if len(raw) * 3 // 4 > settings.cv_max_image_bytes:
        raise AppError(422, "IMAGE_TOO_LARGE", "That photo is too large. Please use one under 8 MB.")
    try:
        img = Image.open(io.BytesIO(base64.b64decode(raw, validate=False)))
        img.load()
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (binascii.Error, ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError(422, "INVALID_IMAGE", "That photo couldn't be read. Please take it again.") from exc
    if min(img.size) < MIN_SIDE:
        raise AppError(422, "IMAGE_TOO_SMALL", "That photo is too small. Please use your phone camera.")
    scale = min(1.0, max_side / max(img.size))
    if scale < 1:
        img = img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def shrink(img_bgr: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale >= 1:
        return img_bgr
    return cv2.resize(img_bgr, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def jpeg_bytes(img_bgr: np.ndarray) -> bytes:
    """The photo as JPEG for the GPU app (it finds and crops the face itself)."""
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise AppError(500, "INTERNAL_ERROR", "Couldn't prepare the photo.")
    return buf.tobytes()


def jpeg_b64(img_bgr: np.ndarray, height: int = PREVIEW_HEIGHT) -> str:
    h, w = img_bgr.shape[:2]
    if h > height:
        img_bgr = cv2.resize(img_bgr, (round(w * height / h), height), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        raise AppError(500, "INTERNAL_ERROR", "Couldn't make the preview.")
    return base64.b64encode(buf.tobytes()).decode()


def _require_models() -> None:
    if _gate is None or _mesh is None or _hair is None:
        raise AppError(503, "MODEL_UNAVAILABLE", "Hairstyle previews are temporarily unavailable. Please try again later.")


def _style_key(entry: CatalogEntry) -> tuple:
    f = entry.features
    return f.length, f.bangs, f.wavy


def reasons_for(e: CatalogEntry, face_shape: str, face: FaceFeatures | None, hair_length: str | None,
                hair_wavy: bool | None, occasion: str | None, outfit: str | None) -> tuple[float, str, str, str]:
    """(score 0..1, combined reason, why it suits the face, why it suits the outfit) for one style."""
    s = suitability(face_shape, e.features)
    delta, personal = personal_fit(e.features, hair_length, hair_wavy, occasion, outfit)
    f_delta, featured = feature_fit(e.features, face)
    # the stylist's face-shape table by name (3 Dec 2026): it decides more than the measured mask shape
    t_delta, table_reason = shape_fit(e.name, e.features.gender, face_shape)
    score = max(0.0, min(1.0, s.score + delta + f_delta + t_delta))
    face_reason = f"{table_reason}." if table_reason else reason_text(face_shape, s)
    if featured:
        face_reason = f"{face_reason[:-1]}; {featured[0]}."
    outfit_bits = [p for p in personal if "outfit" in p]
    other = [p for p in personal if "outfit" not in p]
    reason = face_reason if not other else f"{face_reason[:-1]}; {', '.join(other[:2])}."
    outfit_reason = (outfit_bits[0][0].upper() + outfit_bits[0][1:] + ".") if outfit_bits else ""
    if outfit_reason:
        reason = f"{reason[:-1]}; {outfit_bits[0]}."
    return score, reason, face_reason, outfit_reason


def rank(
    entries: list[CatalogEntry], face_shape: str, gender: str | None, count: int, *,
    hair_length: str | None = None, hair_wavy: bool | None = None, occasion: str | None = None,
    outfit: str | None = None, uncovered: dict[str, float] | None = None, face: FaceFeatures | None = None,
) -> list[tuple[CatalogEntry, float, str]]:
    """Best-suited styles first, varied (one per look before repeats).

    Score = face-shape suitability + personal fit (length the user can wear
    today, texture, occasion, the chosen outfit). `uncovered` is only given for the 2D overlay:
    styles missing from it would sit over an eye and are left out, and styles
    that leave more of the user's own hair showing rank lower (it gets painted
    over). Nobody is refused for having long or full hair (spec §23.27)."""
    pool = [e for e in entries if gender is None or e.features.gender == gender]
    if uncovered is not None:
        pool = [e for e in pool if e.id in uncovered]
    scored = []
    for e in pool:
        score, reason, _, _ = reasons_for(e, face_shape, face, hair_length, hair_wavy, occasion, outfit)
        order = score - (0.2 * uncovered[e.id] if uncovered is not None else 0.0)
        scored.append((e, order, reason, score))
    scored.sort(key=lambda t: t[1], reverse=True)
    picked, seen = [], set()
    for e, _, reason, score in scored:  # first pass: one per look
        if _style_key(e) not in seen:
            picked.append((e, score, reason))
            seen.add(_style_key(e))
        if len(picked) == count:
            break
    for e, _, reason, score in scored:  # then fill up
        if len(picked) == count:
            break
        if all(e is not p[0] for p in picked):
            picked.append((e, score, reason))
    return picked


def stylist_rank(
    img: np.ndarray, entries: list[CatalogEntry], face_shape: str, gender: str | None, count: int, *,
    facts: dict, uncovered: dict[str, float] | None = None, **personal,
) -> list[tuple[CatalogEntry, float, str]]:
    """The AI stylist's picks (ai_stylist.py: it sees the photo) from the rules' order, each with its own
    reason; the rules' picks fill any gap, and are used alone when the AI can't help (2 Dec 2026)."""
    ordered = rank(entries, face_shape, gender, len(entries), uncovered=uncovered, **personal)
    by_id = {e.id: (e, score, reason) for e, score, reason in ordered}
    styles = [{"id": e.id, "name": e.name, "traits": e.traits} for e, _, _ in ordered]
    chosen = ai_stylist.pick(img, styles, count, facts)
    picked = [(by_id[sid][0], by_id[sid][1], why or by_id[sid][2]) for sid, why in chosen]
    for e, score, reason in rank(entries, face_shape, gender, count, uncovered=uncovered, **personal):
        if len(picked) >= count:
            break
        if all(e is not p[0] for p in picked):
            picked.append((e, score, reason))
    return picked


def _lightx_on() -> bool:
    """LightX draws the hair: its key is set and the engine setting allows it (auto / lightx)."""
    return lightx_client.enabled() and settings.hairstyle_engine in ("auto", "lightx")


def head_closeup(big: np.ndarray, anchors_small: dict, small_shape: tuple) -> bytes | None:
    """A close-up of the head and shoulders of `big` for Qwen (3 Dec 2026): on a photo where the head is
    small, the drawing has few pixels for the hair. `anchors_small` are in the measured copy's pixels
    (`small_shape`). Room above the head for tall styles and down to the chest for long ones. None when the
    head already fills most of the photo (then the whole photo is sent)."""
    try:
        s = big.shape[1] / small_shape[1]
        top, chin = np.array(anchors_small["forehead"], float) * s, np.array(anchors_small["chin"], float) * s
        le, re_ = np.array(anchors_small["left_eye"], float) * s, np.array(anchors_small["right_eye"], float) * s
    except (KeyError, TypeError, ValueError):
        return None
    face_h = max(1.0, chin[1] - top[1])
    cx = (le[0] + re_[0]) / 2
    h, w = big.shape[:2]
    x0, x1 = int(max(0, cx - 1.7 * face_h)), int(min(w, cx + 1.7 * face_h))
    y0, y1 = int(max(0, top[1] - 1.1 * face_h)), int(min(h, chin[1] + 1.9 * face_h))
    if (x1 - x0) * (y1 - y0) > 0.7 * w * h or x1 - x0 < 64 or y1 - y0 < 64:
        return None
    return jpeg_bytes(big[y0:y1, x0:x1])


def line_up(original_jpeg: bytes, drawn_jpeg: bytes) -> bytes:
    """The drawing moved and scaled so the face sits exactly where it is in the photo (3 Dec 2026: LightX
    sometimes zooms out, so the face came back smaller and higher and before/after didn't line up). By the
    eyes, chin and forehead of both faces; unchanged when either face can't be found or it already fits."""
    if _mesh is None:
        return drawn_jpeg
    a = cv2.imdecode(np.frombuffer(original_jpeg, np.uint8), cv2.IMREAD_COLOR)
    b = cv2.imdecode(np.frombuffer(drawn_jpeg, np.uint8), cv2.IMREAD_COLOR)
    if a is None or b is None:
        return drawn_jpeg
    pa, pb = anchors(_mesh.detect(a), a.shape[1], a.shape[0]), anchors(_mesh.detect(b), b.shape[1], b.shape[0])
    if pa is None or pb is None:
        return drawn_jpeg
    keys = ("left_eye", "right_eye", "chin", "forehead")
    src = np.array([pb[k] for k in keys], np.float32)
    dst = np.array([pa[k] for k in keys], np.float32)
    m, _ = cv2.estimateAffinePartial2D(src, dst)
    if m is None:
        return drawn_jpeg
    scale = float(np.hypot(m[0, 0], m[1, 0]))
    shift = float(np.hypot(m[0, 2], m[1, 2]))
    if abs(scale - 1) < 0.03 and shift < 0.015 * a.shape[1]:
        return drawn_jpeg  # already lined up
    out = cv2.warpAffine(b, m, (a.shape[1], a.shape[0]), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return buf.tobytes() if ok else drawn_jpeg


def hair_colour_name(img_bgr: np.ndarray, hair_mask: np.ndarray | None) -> str | None:
    """The user's hair colour in words (black, dark brown, brown, light brown, blonde, grey), from the
    median of their hair pixels; None when too little hair shows. Told to the AI so the new style keeps it."""
    if hair_mask is None:
        return None
    m = hair_mask > (0.5 if hair_mask.dtype != np.uint8 else 127)
    if m.shape != img_bgr.shape[:2] or m.sum() < 400:
        return None
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)[m].astype(np.float32)
    lab = lab[lab[:, 0] <= np.percentile(lab[:, 0], 85)]  # sky or skin through the strands left out
    lum, a, b = np.median(lab, axis=0)
    chroma = float(np.hypot(a - 128, b - 128))
    if lum > 150 and chroma < 10:
        return "grey"
    if lum < 70:
        return "black"
    if lum < 100:
        return "dark brown"
    if lum < 135:
        return "brown"
    return "light brown" if lum < 165 else "blonde"


def chosen_styles(style_ids: list[str], face_shape: str, face: FaceFeatures | None, hair_length: str | None,
                  hair_wavy: bool | None, occasion: str | None, outfit: str | None) -> list[tuple[CatalogEntry, float, str]]:
    """The styles the user picked in the gallery (2 Dec 2026, the user: "predefined hairstyles that the user
    can check and generate on their face"), in their order, each with the rules' score and reason; unknown
    ids are skipped. An empty pick is refused (422), never silently replaced by other styles."""
    by_id = {e.id: e for e in [*_catalog, *_extras]}
    out = []
    for sid in dict.fromkeys(style_ids):
        e = by_id.get(sid)
        if e is not None:
            score, reason, _, _ = reasons_for(e, face_shape, face, hair_length, hair_wavy, occasion, outfit)
            out.append((e, score, reason))
    if not out:
        raise AppError(422, "UNKNOWN_STYLES", "Those hairstyles aren't in the gallery any more. Please pick again.",
                       {"reason": "UNKNOWN_STYLES"})
    return out


_THUMBS: dict[str, str] = {}
THUMB_BG = (239, 251, 247)  # creamy light green, in BGR (the app's card colour #F7FBEF)


def pad_for_head(rgba: np.ndarray, anchors: dict) -> tuple[np.ndarray, dict]:
    """The cut-out with transparent room around it for the whole head and a bit of neck (most are cut
    off at the chin), and its anchors moved to match."""
    try:
        chin, top = np.array(anchors["chin"], float), np.array(anchors["forehead"], float)
    except (KeyError, TypeError, ValueError):
        return rgba, anchors
    h, w = rgba.shape[:2]
    face_h = chin[1] - top[1]
    pad_top = int(max(0, -(top[1] - 0.7 * face_h)))
    pad_bottom = int(max(0, chin[1] + 0.35 * face_h - h))
    side = max(pad_top, pad_bottom) // 2
    out = cv2.copyMakeBorder(rgba, pad_top, pad_bottom, side, side, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    moved = {k: [v[0] + side, v[1] + pad_top] for k, v in anchors.items() if isinstance(v, (list, tuple))}
    return out, moved


def mannequin_under(bg: np.ndarray, anchors: dict) -> np.ndarray:
    """A featureless grey head and neck drawn on `bg` where the cut-out's face was (its anchors: eyes,
    forehead, chin), like the gallery's AI-drawn mannequin pictures."""
    try:
        le, re_ = np.array(anchors["left_eye"], float), np.array(anchors["right_eye"], float)
        chin, top = np.array(anchors["chin"], float), np.array(anchors["forehead"], float)
    except (KeyError, TypeError, ValueError):
        return bg
    eyes = abs(le[0] - re_[0])
    cx = (le[0] + re_[0]) / 2
    head_top = top[1] - 0.3 * (chin[1] - top[1])  # the skull above the forehead point
    cy, ry, rx = (head_top + chin[1]) / 2, (chin[1] - head_top) / 2, eyes * 1.15
    out = bg.copy()
    grey, shade = (205, 205, 205), (185, 185, 185)
    neck_w = rx * 0.55
    cv2.rectangle(out, (int(cx - neck_w), int(chin[1] - ry * 0.3)), (int(cx + neck_w), bg.shape[0]), shade, -1)
    cv2.ellipse(out, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, grey, -1, cv2.LINE_AA)
    return cv2.GaussianBlur(out, (0, 0), 1.2)


def style_thumb(e: CatalogEntry, width: int = 180) -> str:
    """The style's hair alone on the app's creamy card colour, a small JPEG (base64), made once. The catalog's
    reference photos are of other people (CelebAMask-HQ): only their hair is shown."""
    if e.id not in _THUMBS and e.guide:  # an extra style: its mannequin picture, a centred square
        pic = cv2.imread(e.guide)
        if pic is None:
            return ""
        h, w = pic.shape[:2]
        side = min(h, w)
        pic = cv2.resize(pic[(h - side) // 2:(h - side) // 2 + side, (w - side) // 2:(w - side) // 2 + side],
                         (width, width), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", pic, [cv2.IMWRITE_JPEG_QUALITY, 84])
        _THUMBS[e.id] = base64.b64encode(buf.tobytes()).decode("ascii") if ok else ""
    if e.id not in _THUMBS:
        rgba, anchors = pad_for_head(e.asset.rgba, e.asset.anchors)
        alpha = rgba[..., 3:4].astype(np.float32) / 255.0
        bgr = rgba[..., :3].astype(np.float32)  # cv2 read it as BGRA already (3 Dec 2026: was swapped: blue hair)
        # one natural dark brown for every picture, the strands' light kept (some references are dyed grey or
        # red; the preview keeps the user's own colour anyway)
        lum = cv2.cvtColor(rgba[..., :3], cv2.COLOR_BGR2GRAY).astype(np.float32)[..., None] / 255.0
        lum = np.clip((lum - lum.mean()) * 1.2 + 0.25, 0, 1)
        bgr = np.array([18, 22, 30], np.float32) + lum * np.array([70, 88, 115], np.float32)
        bg = np.empty_like(bgr)
        bg[:] = THUMB_BG
        # 3 Dec 2026: a plain grey mannequin head under the hair (the hair alone read as a floating arc)
        bg = mannequin_under(bg, anchors)
        img = (bgr * alpha + bg * (1 - alpha)).astype(np.uint8)
        h, w = img.shape[:2]
        img = cv2.resize(img, (width, round(h * width / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])
        _THUMBS[e.id] = base64.b64encode(buf.tobytes()).decode("ascii") if ok else ""
    return _THUMBS[e.id]


def thumb_b64(jpeg: bytes, width: int = 160) -> str | None:
    """A small copy of a preview for the wardrobe card (SFR-035/036): ~5-10 KB."""
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
        img.thumbnail((width, width * 2))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=72, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:  # noqa: BLE001 - a missing thumbnail must never fail the suggestions
        return None


def recommend(img: np.ndarray, gender: str | None, count: int, occasion: str | None = None,
              user_texture: str | None = None, outfit: str | None = None,
              full: np.ndarray | None = None, whole: bool = False,
              style_ids: list[str] | None = None) -> HairstyleResponse:
    """Synchronous; always called in a worker thread. `img` (at most MAX_SIDE) is measured; `full` (the
    photo at up to GPU_MAX_SIDE) goes to the AI preview, so the new hair keeps the photo's detail.
    `whole`: a window cut from a full-body picture (full_body.py): no face gate (the window is enlarged,
    so never razor sharp, and the picture is our own try-on), and every preview and the original are
    the whole window, to be laid back into the picture."""
    from services.cv_analysis.structure import face_structure

    assert _gate is not None and _mesh is not None and _hair is not None
    if not whole:
        # Qwen redraws the head at any angle: an uploaded photo may lean more than the camera guide allows
        verdict = _gate.check(img, None, max_tilt=QWEN_MAX_TILT if gpu_client.qwen_enabled() else MAX_TILT_DEG)
        if not verdict.ready:
            raise AppError(422, verdict.code or "NO_FACE", verdict.message, {"reason": verdict.code})
    h, w = img.shape[:2]
    points = _mesh.detect(img)
    face = face_structure(points, w, h)
    user_anchors = anchors(points, w, h)
    if face is None or user_anchors is None:
        raise AppError(422, "NO_FACE", "We couldn't see your face clearly. Please take the photo again.",
                       {"reason": "NO_FACE"})
    if face.face_shape is None:
        raise AppError(422, "FACE_TURNED", "Look straight at the camera so we can measure your face shape.",
                       {"reason": "FACE_TURNED"})
    if not any(gender is None or e.features.gender == gender for e in _catalog):
        raise AppError(503, "CATALOG_MISSING", f"No {gender} hairstyles are set up yet.")
    user_hair = _hair.hair_mask(img)
    hair = hair_profile(img, user_hair, user_anchors)
    features = measure(points, w, h, user_hair)
    if features is not None and features.turn > MAX_HAIR_TURN:
        raise AppError(422, "FACE_TURNED", TURNED_MESSAGE, {"reason": "FACE_TURNED"})
    if user_texture in ("straight", "wavy"):
        wavy, texture_source = user_texture == "wavy", "user"
    elif hair.wavy is not None:
        wavy, texture_source = hair.wavy, "estimated"
    else:
        wavy, texture_source = None, "unknown"
    common = {
        "face_shape": face.face_shape, "face_shape_note": face.note,
        "length_to_cheek": face.length_to_cheek, "forehead_to_cheek": face.forehead_to_cheek,
        "jaw_to_cheek": face.jaw_to_cheek, "hair_length": hair.length,
        "hair_texture": None if wavy is None else ("wavy" if wavy else "straight"),
        "hair_texture_source": texture_source,
        "face_analysis": describe(features) if features else [],
        "photo_limits": limits(features) if features else [],
    }
    personal = {"hair_length": hair.length, "hair_wavy": wavy, "occasion": occasion, "outfit": outfit,
                "face": features}
    facts = {"face_shape": face.face_shape, "current_hair_length": hair.length,
             "hair_texture": common["hair_texture"], "occasion": occasion, "outfit": outfit, "gender": gender}

    def extra(e: CatalogEntry) -> dict:
        """The style's traits and why it suits this face and this outfit, for its card."""
        _, _, face_reason, outfit_reason = reasons_for(e, face.face_shape, features, hair.length, wavy, occasion,
                                                       outfit)
        return {"traits": e.traits, "face_reason": face_reason, "outfit_reason": outfit_reason}

    # 0. Realistic previews from the LightX API (3 Dec 2026, the user's choice: a simple API key, no Modal)
    if _lightx_on():
        picked = (chosen_styles(style_ids, face.face_shape, features, hair.length, wavy, occasion, outfit)
                  if style_ids else stylist_rank(img, [*_catalog, *_extras], face.face_shape, gender, min(count, 4),
                                                 facts=facts, **personal))
        colour = hair_colour_name(img, user_hair)
        try:
            original, drawn, _ = lightx_client.draw(full if full is not None else img,
                                                   {e.id: lightx_client.prompt_for(e.name, e.traits, colour)
                                                    for e, _, _ in picked[:4]})
        except lightx_client.LightXError as exc:
            logger.warning("LightX unavailable: %s", exc)
            drawn, original = {}, b""
        drawn = {sid: line_up(original, jpeg) for sid, jpeg in drawn.items()}  # LightX may zoom out
        previews = [HairstylePreview(
            hairstyle_id=e.id, name=e.name, colour=e.colour, reason=reason, score=round(score, 3),
            preview_base64=base64.b64encode(drawn[e.id]).decode("ascii"), renderer="ai",
            thumb_base64=thumb_b64(drawn[e.id]), **extra(e),
        ) for e, score, reason in picked if e.id in drawn]
        if previews:
            return HairstyleResponse(**common, default=previews[0], alternatives=previews[1:],
                                     original_base64=base64.b64encode(original).decode("ascii"), renderer="ai")
        # never the flat 2D cut-out instead (the user: it "breaks the hair"): say what happened
        raise AppError(503, "AI_DRAWING_BUSY", "The AI hairstyle service didn't answer just now (or its free "
                       "credits are used up). Please try again in a minute.", {"reason": "AI_DRAWING_BUSY"})

    # 1. Realistic previews: HairFastGAN on the GPU replaces the user's own hair.
    note = ""
    if gpu_client.enabled():
        picked = (chosen_styles(style_ids, face.face_shape, features, hair.length, wavy, occasion, outfit)
                  if style_ids else stylist_rank(img, _catalog, face.face_shape, gender, count, facts=facts, **personal))
        big = full if full is not None else img
        out = gpu_client.render(jpeg_bytes(big), [e.id for e, _, _ in picked],
                                qwen_jpeg=head_closeup(big, user_anchors, img.shape),
                                **({"full_frame": True} if whole else {})) if picked else None
        if out:
            previews = [HairstylePreview(
                hairstyle_id=e.id, name=e.name, colour=e.colour, reason=reason, score=round(score, 3),
                preview_base64=base64.b64encode(out["previews"][e.id]).decode("ascii"), renderer="ai",
                thumb_base64=thumb_b64(out["previews"][e.id]), **extra(e),
            ) for e, score, reason in picked if e.id in out.get("previews", {})]
            if previews:
                if "own_hair_over_clothes" in (out.get("notes") or []):
                    common["photo_limits"] = [*common["photo_limits"], OWN_HAIR_NOTE]
                return HairstyleResponse(**common, default=previews[0], alternatives=previews[1:],
                                         original_base64=base64.b64encode(out["original"]).decode("ascii"),
                                         renderer="ai")
        if gpu_client.qwen_enabled():
            # never the flat 2D cut-out (the user: it "breaks the hair"): say what happened
            raise AppError(503, "AI_DRAWING_BUSY", "The AI hairstyle drawing didn't finish just now. Please try "
                           "again in a minute.", {"reason": "AI_DRAWING_BUSY"})
        note = "Showing a quick 2D preview: the realistic AI preview isn't available right now."

    # 2. The CPU 2D overlay: the user's hair the style doesn't cover is painted over.
    user_skin = skin_luma(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), points)
    uncovered, alphas = {}, {}
    for e in _catalog:
        if gender is None or e.features.gender == gender:
            alpha = warp(e.asset, user_anchors, (w, h))[..., 3] / 255.0
            if covers_eyes(user_anchors, alpha):
                continue  # misaligned on this face: it would hang over an eye
            uncovered[e.id] = coverage(user_hair, alpha)
            alphas[e.id] = alpha
    picked = ([p for p in chosen_styles(style_ids, face.face_shape, features, hair.length, wavy, occasion, outfit)
               if p[0].id in uncovered] if style_ids else
              stylist_rank(img, _catalog, face.face_shape, gender, count, facts=facts, uncovered=uncovered, **personal))
    if not picked and style_ids and all(s.startswith("x-") for s in style_ids):
        # the gallery's extra styles are drawn only by the AI, and it didn't answer
        raise AppError(503, "AI_DRAWING_BUSY", "These hairstyles are drawn by the AI, which is busy right now. "
                       "Please try again in a minute.", {"reason": "AI_DRAWING_BUSY"})
    if not picked:
        raise AppError(422, "STYLES_DONT_FIT_PHOTO",
                       "We couldn't line the hairstyles up with this photo. Please take a straight-on photo "
                       "with your whole head in the circle.", {"reason": "STYLES_DONT_FIT_PHOTO"})
    # One crop for every preview and the original, so before/after line up (a window: all of it).
    boxes = [head_crop(img.shape, user_anchors, alphas[e.id]) for e, _, _ in picked]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    if whole:
        x0, y0, x1, y1 = 0, 0, img.shape[1], img.shape[0]
    previews = []
    for e, score, reason in picked:
        out_img = render(img, user_anchors, e.asset, user_hair, user_skin)
        preview = jpeg_b64(out_img[y0:y1, x0:x1])
        previews.append(HairstylePreview(
            hairstyle_id=e.id, name=e.name, colour=e.colour, reason=reason, score=round(score, 3),
            preview_base64=preview, renderer="overlay", thumb_base64=thumb_b64(base64.b64decode(preview)),
            **extra(e),
        ))
    return HairstyleResponse(**common, default=previews[0], alternatives=previews[1:],
                             original_base64=jpeg_b64(img[y0:y1, x0:x1]), renderer="overlay", note=note)


# ── endpoints ────────────────────────────────────────────────────────────────


@app.post("/hairstyles/face-check", response_model=FaceCheckResponse,
          responses={422: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}})
async def face_check(body: FaceCheckRequest) -> FaceCheckResponse:
    _require_models()
    assert _gate is not None
    img = await run_in_threadpool(decode, body.image_base64, FRAME_MAX_SIDE)
    circle = Circle(body.circle.cx, body.circle.cy, body.circle.r) if body.circle else None
    result = await run_in_threadpool(_gate.check, img, circle)
    gpu_client.warm()  # the camera is open: get the GPU ready for the photo (spec §23.27)
    return FaceCheckResponse(
        ready=result.ready, code=result.code, message=result.message,
        face_box=[round(v, 4) for v in result.face_box] if result.face_box else None,
        sharpness=result.sharpness if result.sharpness is None or math.isfinite(result.sharpness) else None,
        brightness=result.brightness,
    )


@app.get("/hairstyles/catalog", response_model=HairstyleCatalogResponse)
async def style_catalog(gender: Literal["male", "female"] | None = None) -> HairstyleCatalogResponse:
    """Every style in the gallery (2 Dec 2026): name, what makes it, length, and a small picture of the hair.
    The app shows them as tiles; the user picks up to 4 and POST /hairstyles draws exactly those."""
    if not _catalog:
        raise AppError(503, "CATALOG_MISSING", "The hairstyle gallery isn't set up yet.")
    gpu_client.warm()  # browsing the gallery means a drawing is coming: start the GPU now (3 Dec 2026)
    entries = [e for e in [*_catalog, *_extras] if gender is None or e.features.gender == gender]
    lengths = {**GALLERY_LENGTH, **{s["id"]: s["length"] for s in EXTRA_STYLES}}
    styles = await run_in_threadpool(lambda: [CatalogStyle(
        hairstyle_id=e.id, name=e.name, traits=e.traits, gender=e.features.gender,
        length=lengths.get(e.id, e.features.length), bangs=e.features.bangs, wavy=e.features.wavy,
        thumb_base64=style_thumb(e)) for e in entries])
    order = {"short": 0, "medium": 1, "long": 2, "updo": 3}
    styles.sort(key=lambda s: (order.get(s.length, 3), s.name))
    return HairstyleCatalogResponse(styles=styles)


@app.post("/hairstyles", response_model=HairstyleResponse,
          responses={422: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}})
async def suggest_hairstyles(body: HairstyleRequest) -> HairstyleResponse:
    _require_models()
    if not _catalog:
        raise AppError(503, "CATALOG_MISSING",
                       "Hairstyle previews aren't set up yet (the hairstyle catalog hasn't been built).")
    big = await run_in_threadpool(decode, body.image_base64, GPU_MAX_SIDE)
    if body.full_body:
        res = await run_in_threadpool(recommend_full_body, big, body)
    else:
        try:
            res = await run_in_threadpool(recommend, shrink(big, MAX_SIDE), body.gender, body.count, body.occasion,
                                          body.hair_texture, body.outfit, big, False, body.style_ids)
        except AppError as exc:
            # 3 Dec 2026: a full-body photo (often the profile photo) has a face too small to find: the head
            # is found by the body pose instead, and its enlarged head-and-shoulders window is drawn on
            if exc.code not in ("NO_FACE", "FACE_TOO_SMALL") or _pose is None:
                raise
            try:
                res = await run_in_threadpool(recommend_full_body, big, body, False)
            except AppError:
                raise exc from None
    tip = colour_tip(body.skin_undertone, body.skin_tone)
    return res.model_copy(update={"colour_tip": tip}) if tip else res


def recommend_full_body(picture: np.ndarray, body: HairstyleRequest, lay_back_into: bool = True) -> HairstyleResponse:
    """"Complete your look": hairstyles on the try-on's whole-body picture (full_body.py). The head and
    shoulders window is measured and given its hairstyles, then each preview is the whole picture with
    only that window's new hair laid in; the original is the picture as the try-on made it."""
    if _pose is None:
        raise AppError(503, "MODEL_UNAVAILABLE", "Hairstyles on your outfit are temporarily unavailable.")
    h, w = picture.shape[:2]
    points, _ = _pose.detect(shrink(picture, MAX_SIDE))
    window = head_window(points, w, h)
    if window is None:
        raise AppError(422, "NO_FACE", "We couldn't find your head in this picture, so a hairstyle can't be added.",
                       {"reason": "NO_FACE"})
    x0, y0, x1, y1 = window
    crop = enlarge(picture[y0:y1, x0:x1])
    res = recommend(shrink(crop, MAX_SIDE), body.gender, body.count, body.occasion, body.hair_texture, body.outfit,
                    crop, whole=True, style_ids=body.style_ids)
    if not lay_back_into:  # a far-away photo (3 Dec 2026): the head-and-shoulders window itself is the preview
        return res

    def into_picture(b64: str) -> tuple[str, str | None]:
        drawn = cv2.imdecode(np.frombuffer(base64.b64decode(b64), np.uint8), cv2.IMREAD_COLOR)
        ok, buf = cv2.imencode(".jpg", lay_back(picture, window, drawn), [cv2.IMWRITE_JPEG_QUALITY, 92])
        if not ok:
            raise AppError(500, "INTERNAL_ERROR", "Couldn't make the preview.")
        return base64.b64encode(buf.tobytes()).decode("ascii"), thumb_b64(buf.tobytes())

    previews = []
    for p in [res.default, *res.alternatives]:
        image, thumb = into_picture(p.preview_base64)
        previews.append(p.model_copy(update={"preview_base64": image, "thumb_base64": thumb}))
    ok, buf = cv2.imencode(".jpg", picture, [cv2.IMWRITE_JPEG_QUALITY, 92])
    limits_ = list(res.photo_limits)
    if max(x1 - x0, y1 - y0) < SMALL_WINDOW_PX:
        # 24 Nov 2026: a 573 x 764 try-on gave a head too small for clean hair edges
        limits_.append("Your head is small in this picture, so the new hair's edges are less clean. A try-on from a "
                       "closer or sharper photo gives a better hairstyle preview.")
    return res.model_copy(update={"default": previews[0], "alternatives": previews[1:], "photo_limits": limits_,
                                  "original_base64": base64.b64encode(buf.tobytes()).decode("ascii")})


# 25 Nov 2026: the user's own hair is removed under a new style; long hair lying over the clothes can
# leave its thinnest tips faintly (they look like the fabric)
OWN_HAIR_NOTE = ("Your own long hair lies over your clothes here. We remove it under the new style, but a few very "
                 "thin strands may still show faintly on your shoulders.")
TURNED_MESSAGE = ("Your head is turned to the side in this photo, so a new hairstyle would look like a wig. "
                  "Please use a photo where you look straight at the camera.")
SMALL_WINDOW_PX = 450  # a head-and-shoulders window smaller than this in the picture: less exact hair
