"""The 3D turn of a finished try-on (2 Dec 2026, the user: "a model or dummy of the user in the clothes that
rotates; don't ask me for four photos").

From the ONE finished try-on picture, PSHuman (CVPR 2025, code MIT; since 2 Dec 2026, chosen over LHM after
a side-by-side test: it keeps the person's own pose, body shape and the garment's print all round, where
LHM forced arms-out and ballooned loose kameez) draws the person from 6 more sides, fits a textured 3D
model and renders it from 36 angles (every 10 degrees) on a Modal A100: services/tryon/pshuman_app.py,
deployed as `smartfit-pshuman` (function `spin`; the LHM app `smartfit-spin3d` stays as a fallback via
SPIN3D_MODAL_APP). The app shows the frames as a drag-to-turn view.

Honest limits, also shown in the app: the back and sides are drawn by the model (it never saw them), the
3D view is softer than the try-on photo, and very loose clothes (a wide kameez, a dupatta) can puff out.

* ModalSpin3D: the real thing, spawned so no request is held open for the 1-2 minutes it takes.
* MockSpin3D: TEST MODE (TRYON_BACKEND=mock): the try-on picture squeezed to fake a turn, labelled.
"""

from __future__ import annotations

import io
import logging
import math
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal, Protocol

from PIL import Image, ImageDraw

from shared.config import settings

logger = logging.getLogger("smartfit.tryon.spin3d")

FRAMES = 36  # every 10 degrees
ESTIMATED_SECONDS = 210  # PSHuman: ~2 min warm, ~4 min when the GPU starts cold (2 Dec 2026)


@dataclass
class SpinOutcome:
    state: Literal["pending", "done", "failed"]
    frames: list[bytes] = field(default_factory=list)  # JPEG, frame 0 = facing the camera
    message: str | None = None


class Spin3DRunner(Protocol):
    mode: Literal["modal", "mock"]

    def submit(self, picture_jpeg: bytes) -> str: ...

    def poll(self, call_id: str) -> SpinOutcome: ...


class ModalSpin3D:
    mode: Literal["modal", "mock"] = "modal"

    def __init__(self, app_name: str) -> None:
        import modal

        self._modal = modal
        self._fn = modal.Function.from_name(app_name, "spin")

    def submit(self, picture_jpeg: bytes) -> str:
        return self._fn.spawn([("front", picture_jpeg)], FRAMES).object_id

    def poll(self, call_id: str) -> SpinOutcome:
        try:
            out = self._modal.FunctionCall.from_id(call_id).get(timeout=0)
        except TimeoutError:
            return SpinOutcome("pending")
        except Exception as exc:  # noqa: BLE001
            if type(exc).__name__ == "TimeoutError":
                return SpinOutcome("pending")
            logger.warning("3D turn call %s failed: %s", call_id, type(exc).__name__)
            return SpinOutcome("failed", message="The 3D view couldn't be made from this try-on. Please try again.")
        result = out[0] if isinstance(out, list) and out else {}
        frames = [f for f in result.get("frames") or [] if isinstance(f, bytes | bytearray)]
        if not result.get("ok") or len(frames) < FRAMES // 2:
            logger.warning("3D turn produced no frames: %s", (result.get("log") or "")[-400:])
            return SpinOutcome("failed", message="The 3D view couldn't be made from this try-on. A photo where "
                                                 "you stand straight, head to feet, works best.")
        return SpinOutcome("done", frames=[bytes(f) for f in frames])


class MockSpin3D:
    """TEST MODE: the picture narrowed with the cosine of the angle (a fake turn) and labelled."""

    mode: Literal["modal", "mock"] = "mock"

    def __init__(self, delay_seconds: float) -> None:
        self._delay = delay_seconds
        self._calls: dict[str, tuple[float, bytes]] = {}
        self._lock = threading.Lock()

    def submit(self, picture_jpeg: bytes) -> str:
        call_id = f"mock3d-{uuid.uuid4().hex}"
        with self._lock:
            self._calls[call_id] = (time.monotonic() + self._delay, picture_jpeg)
        return call_id

    def poll(self, call_id: str) -> SpinOutcome:
        with self._lock:
            entry = self._calls.get(call_id)
        if entry is None:
            return SpinOutcome("failed", message="This test-mode 3D view has expired.")
        ready_at, picture = entry
        if time.monotonic() < ready_at:
            return SpinOutcome("pending")
        return SpinOutcome("done", frames=mock_frames(picture))


def mock_frames(picture_jpeg: bytes, n: int = FRAMES) -> list[bytes]:
    src = Image.open(io.BytesIO(picture_jpeg)).convert("RGB")
    src.thumbnail((384, 640))
    w, h = src.size
    out = []
    for k in range(n):
        angle = 2 * math.pi * k / n
        width = max(8, round(w * abs(math.cos(angle))))
        frame = Image.new("RGB", (w, h), "white")
        face = src if math.cos(angle) >= 0 else src.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        frame.paste(face.resize((width, h)), ((w - width) // 2, 0))
        ImageDraw.Draw(frame).text((8, 8), f"TEST MODE 3D {k * 10} deg", fill=(200, 0, 90))
        buf = io.BytesIO()
        frame.save(buf, "JPEG", quality=80)
        out.append(buf.getvalue())
    return out


_runner: Spin3DRunner | None = None


def get_spin_runner() -> Spin3DRunner | None:
    """The configured 3D runner (follows the try-on backend), or None when 3D views are off."""
    global _runner
    if _runner is not None:
        return _runner
    if not settings.spin3d_enabled:
        return None
    if settings.tryon_backend == "mock":
        _runner = MockSpin3D(settings.tryon_mock_delay_seconds)
    elif settings.tryon_backend == "modal":
        try:
            _runner = ModalSpin3D(settings.spin3d_modal_app)
        except Exception as exc:  # noqa: BLE001 - reported as "unavailable", never crashes the service
            logger.warning("3D turn backend unavailable: %s", type(exc).__name__)
            return None
    return _runner


def reset_spin_runner() -> None:
    global _runner
    _runner = None
