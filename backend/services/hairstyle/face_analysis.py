"""Face structure for hairstyle advice (24 Nov 2026): forehead, cheekbones, jaw, chin, hairline and head
angle, measured on the MediaPipe face mesh and the hair segmenter, then described in words and used to
favour the styles that balance them.

Each feature is compared with 256 straight-on CelebA-HQ faces (measured 24 Nov 2026): "broad" is wider
than three quarters of them, "narrow" narrower than a quarter. Nothing is said about a feature that can't
be measured (the forehead under a fringe, a turned head).

Quartiles (25 % / 75 %), each width relative to the cheekbones:
    forehead 0.834 / 0.871   jaw 0.789 / 0.822   chin 0.316 / 0.343
    cheekbones standing out (1 - the wider of forehead and jaw) 0.128 / 0.159
    forehead height (brows to hairline, over brows to chin) 0.325 / 0.444
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from services.hairstyle.shape_classifier import HIGH_TOP, WIDE_SIDES, StyleFeatures

FOREHEAD_Q = (0.834, 0.871)
JAW_Q = (0.789, 0.822)
CHIN_Q = (0.316, 0.343)
CHEEK_Q = (0.128, 0.159)
FOREHEAD_HEIGHT_Q = (0.325, 0.444)
FRINGE_COVERS = 0.20  # less forehead than this between brows and hair: a fringe covers it
TILT_DEG = 12.0
TURN = 0.15
# 29 Nov 2026: turned further than this, the hair model draws a wig-like helmet (the user's 3/4-view photo
# measured 0.23; every photo with a good result 0.02-0.09): the app asks for a straight photo instead
MAX_HAIR_TURN = 0.20
HAIR_HIDDEN = 0.04  # hair this small a share of the head box: covered, tied back or very short
# 25 Nov 2026: a face narrower than this (cheek to cheek, in pixels) is enlarged a lot for the hair model,
# so the new hair comes out soft at its edges: the user is told why and how to get a better preview
SMALL_FACE_PX = 170.0


@dataclass(frozen=True)
class FaceFeatures:
    forehead: str | None  # "broad" | "average" | "narrow"
    jaw: str | None  # "strong" | "average" | "soft"
    chin: str | None  # "square" | "rounded" | "pointed"
    cheekbones: str | None  # "prominent" | "average" | "soft"
    forehead_height: str | None  # "high" | "average" | "low"; None under a fringe or no hair seen
    fringe: bool  # a fringe already covers the forehead
    tilted: bool
    turned: bool
    hair_hidden: bool  # little hair visible: covered (e.g. a hijab), tied back or very short
    face_px: float = 0.0  # the face's width in the photo (cheek to cheek, pixels)
    turn: float = 0.0  # how far the head is turned (0 = straight at the camera)

    @property
    def small(self) -> bool:
        return 0 < self.face_px < SMALL_FACE_PX


def _dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _band(value: float, q: tuple[float, float], low: str, mid: str, high: str) -> str:
    return low if value <= q[0] else high if value >= q[1] else mid


def measure(points: Sequence[tuple[float, float]], w: int, h: int, hair: np.ndarray | None) -> FaceFeatures | None:
    """From the 478 normalised mesh points and the hair probability map (H, W) of the same photo."""
    if len(points) < 468:
        return None
    px = [(x * w, y * h) for x, y in points]
    cheek = _dist(px[234], px[454])
    if cheek <= 0:
        return None
    turn = abs(_dist(px[1], px[234]) - _dist(px[1], px[454])) / cheek
    eyes = (px[33], px[263])
    tilt = abs(math.degrees(math.atan2(eyes[1][1] - eyes[0][1], eyes[1][0] - eyes[0][0])))
    tilt = min(tilt, 180 - tilt)
    turned, tilted = turn > TURN, tilt > TILT_DEG
    fore, jaw = _dist(px[54], px[284]) / cheek, _dist(px[172], px[397]) / cheek
    chin = _dist(px[176], px[400]) / cheek

    height, fringe, hidden = None, False, False
    if hair is not None and hair.shape[:2] == (h, w):
        mask = hair > 0.5
        brow = float(np.mean([px[i][1] for i in (105, 334, 66, 296)]))
        face_len = max(1.0, px[152][1] - brow)
        x0, x1 = sorted((int(px[133][0]), int(px[362][0])))
        hairline = next((y for y in range(int(brow), -1, -1) if mask[y, x0:max(x1, x0 + 1)].mean() > 0.5), None)
        if hairline is not None:
            share = (brow - hairline) / face_len
            if share < FRINGE_COVERS:
                fringe = True
            else:
                height = _band(share, FOREHEAD_HEIGHT_Q, "low", "average", "high")
        top = max(0, int(px[10][1] - 0.6 * face_len))
        left, right = max(0, int(px[234][0] - 0.3 * cheek)), min(w, int(px[454][0] + 0.3 * cheek))
        box = mask[top:int(px[152][1]), left:right]
        hidden = box.size > 0 and float(box.mean()) < HAIR_HIDDEN
    reliable = not turned
    return FaceFeatures(
        forehead=_band(fore, FOREHEAD_Q, "narrow", "average", "broad") if reliable else None,
        jaw=_band(jaw, JAW_Q, "soft", "average", "strong") if reliable else None,
        chin=_band(chin, CHIN_Q, "pointed", "rounded", "square") if reliable else None,
        cheekbones=_band(1 - max(fore, jaw), CHEEK_Q, "soft", "average", "prominent") if reliable else None,
        forehead_height=height if reliable else None, fringe=fringe, tilted=tilted, turned=turned,
        hair_hidden=hidden, face_px=cheek, turn=turn)


def describe(f: FaceFeatures) -> list[str]:
    """The analysis in words, for the app (only what was measured)."""
    out = []
    if f.forehead and f.forehead != "average":
        out.append(f"{f.forehead.capitalize()} forehead")
    if f.forehead_height and f.forehead_height != "average":
        out.append(f"{'High' if f.forehead_height == 'high' else 'Low'} hairline")
    if f.fringe:
        out.append("Fringe over the forehead (hairline not measured)")
    if f.cheekbones == "prominent":
        out.append("Prominent cheekbones")
    if f.jaw and f.jaw != "average":
        out.append("Strong, wide jaw" if f.jaw == "strong" else "Soft, narrow jaw")
    if f.chin and f.chin != "rounded":
        out.append(f"{f.chin.capitalize()} chin")
    if not out and f.forehead:
        out.append("Balanced proportions")
    return out


def limits(f: FaceFeatures) -> list[str]:
    """What made the reading less exact, for the user."""
    out = []
    if f.turned:
        out.append("Your head is turned, so forehead, jaw and chin weren't measured: look straight at the camera.")
    elif f.tilted:
        out.append("Your head is tilted, so the hairstyle may sit slightly off: keep your head straight.")
    if f.small:
        out.append("Your face is small in this photo, so the new hair's edges come out softer. A closer selfie "
                   "(face filling about a third of the picture) gives a sharper, more natural preview.")
    if f.hair_hidden:
        out.append("We could hardly see your hair (covered, tied back or very short). The preview replaces it with "
                   "the new style, and the reading of your face may be a little less exact.")
    return out


def feature_fit(s: StyleFeatures, f: FaceFeatures | None) -> tuple[float, list[str]]:
    """Small adjustments to a style's score for the measured features, each with its reason."""
    if f is None:
        return 0.0, []
    delta, why = 0.0, []
    if f.forehead_height == "high" or f.forehead == "broad":
        if s.bangs:
            delta += 0.08
            why.append("the bangs balance your " + ("high forehead" if f.forehead_height == "high" else "broad forehead"))
    elif f.forehead_height == "low" and s.bangs:
        delta -= 0.05  # a fringe would hide most of a low forehead
    if f.jaw == "strong" and s.length in ("medium", "long"):
        delta += 0.05
        why.append("length past the jaw softens your strong jawline")
    if (f.chin == "pointed" or f.jaw == "soft") and s.length != "long" and s.side_width >= WIDE_SIDES:
        delta += 0.06
        why.append("fullness at the sides balances your " + ("pointed chin" if f.chin == "pointed" else "soft jaw"))
    if f.cheekbones == "prominent" and (s.length == "short" or not s.bangs):
        delta += 0.04
        why.append("keeps your cheekbones on show")
    if f.forehead == "narrow" and s.top_volume >= HIGH_TOP:
        delta += 0.04
        why.append("height on top widens a narrow forehead")
    return delta, why
