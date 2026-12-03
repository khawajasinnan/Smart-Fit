"""Hairstyles on a full-body picture: the virtual try-on's result (24 Nov 2026, "Complete your look").

The face models are short-range: in a head-to-toe picture the face is too small for them and for the
hair transfer. So the body-pose model finds the head and shoulders, a window around them (with room for
long hair) is cut out and enlarged, the hairstyles are drawn on that window, and each is laid back into
the full picture at its own size. Everything outside the window is the try-on picture, untouched: the
outfit, the background and the person stay as the try-on made them.
"""

from __future__ import annotations

from collections.abc import Sequence

import cv2
import numpy as np

WINDOW_LONG_SIDE = 1600  # the window is enlarged to this for the face checks and the hair transfer
FEATHER = 0.04  # share of the window at its edge over which the new picture fades into the old one


def head_window(points: Sequence, w: int, h: int) -> tuple[int, int, int, int] | None:
    """(x0, y0, x1, y1) around the head and shoulders in a picture of w x h, from MediaPipe pose
    landmarks (normalised x, y; 0 nose, 7/8 ears, 11/12 shoulders); None when they aren't found."""
    if len(points) < 13:
        return None
    nose, ear_l, ear_r, sh_l, sh_r = points[0], points[7], points[8], points[11], points[12]
    shoulders = abs(sh_l.x - sh_r.x) * w
    ears = abs(ear_l.x - ear_r.x) * w
    unit = max(shoulders, ears * 2.4, 24.0)  # about the shoulders' width
    cx, cy = nose.x * w, nose.y * h
    x0, x1 = cx - 1.1 * unit, cx + 1.1 * unit
    y0, y1 = cy - 0.95 * unit, cy + 1.35 * unit  # room above the head, and for hair past the shoulders
    x0, y0, x1, y1 = int(max(0, x0)), int(max(0, y0)), int(min(w, x1)), int(min(h, y1))
    if x1 - x0 < 32 or y1 - y0 < 32:
        return None
    return x0, y0, x1, y1


def enlarge(crop: np.ndarray, long_side: int = WINDOW_LONG_SIDE) -> np.ndarray:
    h, w = crop.shape[:2]
    s = long_side / max(h, w)
    if abs(s - 1) < 1e-3:
        return crop
    return cv2.resize(crop, (round(w * s), round(h * s)), interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)


def lay_back(full: np.ndarray, window: tuple[int, int, int, int], drawn: np.ndarray) -> np.ndarray:
    """The full picture with `drawn` (the window with its new hair, any size) laid back in its place,
    fading into the picture over the window's edge (the hair transfer leaves the edge as it was anyway)."""
    x0, y0, x1, y1 = window
    ww, wh = x1 - x0, y1 - y0
    small = cv2.resize(drawn, (ww, wh), interpolation=cv2.INTER_AREA)
    band = max(2, round(FEATHER * min(ww, wh)))
    ramp_x = np.clip(np.minimum(np.arange(ww), np.arange(ww)[::-1]) / band, 0, 1)
    ramp_y = np.clip(np.minimum(np.arange(wh), np.arange(wh)[::-1]) / band, 0, 1)
    # the picture's own edges are no seam: no fade where the window touches them
    if x0 == 0:
        ramp_x[:band] = 1
    if x1 == full.shape[1]:
        ramp_x[-band:] = 1
    if y0 == 0:
        ramp_y[:band] = 1
    if y1 == full.shape[0]:
        ramp_y[-band:] = 1
    a = np.minimum(ramp_y[:, None], ramp_x[None, :])[..., None].astype(np.float32)
    out = full.copy()
    region = out[y0:y1, x0:x1].astype(np.float32)
    out[y0:y1, x0:x1] = np.clip(small.astype(np.float32) * a + region * (1 - a), 0, 255).round().astype(np.uint8)
    return out
