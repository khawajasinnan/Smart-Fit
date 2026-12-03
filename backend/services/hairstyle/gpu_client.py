"""Calls the HairFastGAN app on Modal (spec §23.27) from the CPU hairstyle service.

* render(): one call per request — the user's photo + the chosen style ids ->
  the aligned original and one realistic preview per style.
* warm(): started (fire and forget, at most every WARM_EVERY seconds) when the
  camera screen sends its first face-check, so the GPU is loaded by the time
  the user's photo arrives (a cold start loads ~8 GB of weights).

Never raises to the caller: any problem returns None and the service falls
back to the CPU overlay.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from shared.config import settings

logger = logging.getLogger("smartfit.hairstyle.gpu")

WARM_EVERY = 240.0  # the Modal container stays up 300 s after its last call

_cls = None
_error: str | None = None
_last_warm = 0.0


def _get():
    global _cls, _error
    if not modal_allowed():
        return None
    if _cls is None:
        try:
            import modal

            _cls = modal.Cls.from_name(settings.hairstyle_modal_app, settings.hairstyle_modal_class)
            _error = None
        except Exception as exc:  # noqa: BLE001 — reported in /health, never crashes the service
            _error = f"{type(exc).__name__}: {exc}"[:300]
            logger.warning("Modal hairstyle backend unavailable: %s", _error)
            return None
    return _cls


def modal_allowed() -> bool:
    """Our own GPU apps draw hair only when asked for (HAIRSTYLE_ENGINE=modal): they cost Modal credits
    (3 Dec 2026, the user: "don't use modal credits"; LightX draws instead)."""
    return settings.hairstyle_engine == "modal" and settings.hairstyle_backend == "modal"


def enabled() -> bool:
    return modal_allowed() and _get() is not None


def qwen_enabled() -> bool:
    """The AI drawing (Qwen-Image-Edit) is switched on; it alone draws the gallery's extra styles."""
    return bool(settings.hairstyle_qwen) and modal_allowed()


def error() -> str | None:
    return _error


def warm() -> None:
    """Start the GPU apps, in a background thread, at most every WARM_EVERY seconds. Never waits: the face
    check calls this from the request, and the Modal calls block (2 Dec 2026: with Modal slow to answer,
    they froze the whole hairstyle service and the app's face checks failed as "connection error")."""
    global _last_warm
    if not modal_allowed() or time.monotonic() - _last_warm < WARM_EVERY:
        return
    _last_warm = time.monotonic()
    threading.Thread(target=_warm_now, name="hair-gpu-warm", daemon=True).start()


def _warm_now() -> None:
    try:
        cls = _get()
        if cls is not None:
            cls().warm.spawn()
        if (q := _qwen()) is not None:
            q().warm.spawn()  # Qwen loads ~110 s from cold: start while the camera is open
    except Exception as exc:  # noqa: BLE001
        logger.info("hairstyle GPU warm-up not started (%s)", type(exc).__name__)


_qwen_cls = None


def _qwen():
    """The Qwen-Image-Edit app (qwen_hair_app.py), or None when it is off or can't be reached."""
    global _qwen_cls
    if not settings.hairstyle_qwen or not modal_allowed():
        return None
    if _qwen_cls is None:
        try:
            import modal

            _qwen_cls = modal.Cls.from_name(settings.hairstyle_qwen_app, "QwenHair")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Qwen hair app unavailable: %s", type(exc).__name__)
            return None
    return _qwen_cls


def style_words(e) -> str:
    """The style's traits for Qwen, saying plainly when it has no bangs (3 Dec 2026: for a high ponytail Qwen
    kept the woman's own fringe, and its edge came back over her forehead)."""
    text = f"{e.name} {e.traits}".lower()
    if "bang" in text or "fringe" in text or (e.features.bangs and not e.guide):
        return e.traits
    return f"{e.traits}, no bangs or fringe, the forehead fully visible, no loose strands on the face".lstrip(", ")


def qwen_drawings(face_jpeg: bytes, style_ids: list[str], timeout: float) -> dict[str, bytes]:
    """{style id: JPEG} drawn by Qwen-Image-Edit. All the styles go to ONE GPU in one call (edit_many),
    drawn one after another (~5 s each once loaded): one cold start, far fewer Modal credits (3 Dec 2026;
    it was one GPU per style). Styles it couldn't draw are missing from the result."""
    cls = _qwen()
    if cls is None or not style_ids:
        return {}
    from services.hairstyle.catalog import CATALOG_DIR, load_catalog, load_extra_styles

    base = load_catalog()
    entries = {e.id: e for e in [*base, *load_extra_styles(base)]}
    ids, items = [], []
    for sid in style_ids:
        e = entries.get(sid)
        pic = Path(e.guide) if e is not None and e.guide else CATALOG_DIR / f"{sid}.png"
        if e is None or not pic.exists():
            continue
        # an extra style's guide is the style on a mannequin head; the others are hair cut-outs
        ids.append(sid)
        items.append((pic.read_bytes(), e.name, style_words(e), "mannequin" if e.guide else "cutout"))
    if not items:
        return {}
    try:
        results = cls().edit_many.spawn(face_jpeg, items).get(timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - a timeout, a GPU error: nothing drawn
        logger.warning("Qwen hair not drawn (%s)", type(exc).__name__)
        return {}
    out: dict[str, bytes] = {}
    for sid, r in zip(ids, results or []):
        if isinstance(r, dict) and r.get("ok") and r.get("jpeg"):
            out[sid] = r["jpeg"]
        else:
            logger.info("Qwen hair %s failed: %s", sid, (r or {}).get("message"))
    logger.info("Qwen drew %d of %d styles", len(out), len(style_ids))
    return out


def render(face_jpeg: bytes, style_ids: list[str], timeout: float | None = None,
           full_frame: bool = False, qwen_jpeg: bytes | None = None) -> dict | None:
    """{"original": jpeg, "previews": {id: jpeg}, "failed": {...}} or None (nothing drawn).
    `full_frame`: the whole photo back (a window of a full-body picture), not a head crop.
    `qwen_jpeg`: a close-up of the head for Qwen to draw on (more pixels for the hair); the drawing is
    lined up with the photo by its own face landmarks, so any crop that holds the head works."""
    cls = _get()
    if cls is None:
        return None
    budget = timeout or settings.hairstyle_gpu_timeout_seconds
    started = time.monotonic()
    try:  # the hair app (it lays the drawings in) starts while Qwen draws, so it is ready when they are
        cls().warm.spawn()
    except Exception:  # noqa: BLE001
        pass
    # Qwen-Image-Edit draws first (one GPU per style); the hair app lays only its new hair on the photo
    generated = qwen_drawings(qwen_jpeg or face_jpeg, style_ids, timeout=settings.hairstyle_qwen_timeout_seconds)
    if not generated and qwen_enabled():
        # 3 Dec 2026: never HairFast's own drawing instead (it changed the face and kept the old hair)
        return None
    if generated:
        # 2 Dec 2026, the user: HairFast's own drawings changed the face, kept the reference's hair colour
        # and left the old hair showing. A style Qwen couldn't draw in time is left out, not drawn by it.
        style_ids = [s for s in style_ids if s in generated]
    try:
        kwargs: dict = {"full_frame": True} if full_frame else {}
        if generated:
            kwargs["generated"] = generated
        call = cls().render.spawn(face_jpeg, style_ids, **kwargs)
        out = call.get(timeout=max(30.0, budget - (time.monotonic() - started)))
    except Exception as exc:  # noqa: BLE001 — timeouts, GPU errors, network: fall back
        logger.warning("hairstyle GPU render failed: %s", type(exc).__name__)
        return None
    if not isinstance(out, dict) or not out.get("ok"):
        logger.warning("hairstyle GPU render gave nothing: %s", (out or {}).get("message"))
        return None
    if out.get("failed"):
        logger.info("hairstyle GPU: %d styles failed: %s", len(out["failed"]), list(out["failed"])[:3])
    return out


def reset() -> None:
    """Tests: forget the cached Modal handle."""
    global _cls, _error, _last_warm, _qwen_cls
    _cls, _error, _last_warm, _qwen_cls = None, None, 0.0, None
