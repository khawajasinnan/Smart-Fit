"""The garment photo IDM-VTON sees (21 Nov 2026).

Most Pakistani stores only show garments worn by a model. Given such a photo, IDM-VTON's garment
encoder sees a whole person, background and trousers, so small details (a contrast band collar,
buttons) get lost; the user's kurta came out with a green collar instead of cream and no buttons.

* extract(): when the product photo has a person in it, cut the garment out with the human parsing
  (the same model the try-on uses) and centre it on white, as a flat-lay would be.
* collar_colour(): a collar in another colour than the body of the garment (the kurta's cream band
  collar) is named, so it goes into the caption ("... with cream collar").

Pure numpy/PIL: unit-tested on the CPU, shipped to the Modal image (modal_app.py).
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

try:  # in the backend and its tests
    from services.tryon.person_keep import ARM_LABELS, DRESS, FACE, HAIR, LEFT_LEG, NECK, PANTS, RIGHT_LEG, SCARF, SKIRT, UPPER
except ImportError:  # on the Modal image, both files sit side by side in /opt/smartfit
    from person_keep import ARM_LABELS, DRESS, FACE, HAIR, LEFT_LEG, NECK, PANTS, RIGHT_LEG, SCARF, SKIRT, UPPER

GARMENT_LABELS = {
    "upper_body": (UPPER, DRESS, SCARF),
    "dresses": (UPPER, DRESS, SKIRT, PANTS, SCARF),  # a suit: kameez or kurta with its shalwar/trousers
    "lower_body": (PANTS, SKIRT),
}
PERSON_LABELS = (FACE, HAIR, *ARM_LABELS, LEFT_LEG, RIGHT_LEG)
MIN_PERSON = 0.004  # share of the photo that must be face/hair/arms/legs to call it a model photo

# colour names for captions (RGB anchors)
_NAMES = {
    "white": (245, 245, 242), "cream": (236, 226, 200), "beige": (214, 196, 160), "gold": (200, 160, 70),
    "yellow": (232, 200, 60), "orange": (226, 120, 40), "red": (190, 40, 40), "maroon": (110, 25, 35),
    "pink": (226, 120, 160), "purple": (110, 60, 130), "blue": (50, 90, 180), "navy": (30, 40, 80),
    "teal": (30, 110, 110), "green": (60, 130, 70), "olive": (110, 120, 60), "mint": (170, 220, 190),
    "brown": (110, 70, 40), "grey": (128, 128, 128), "black": (25, 25, 25),
}


def has_person(parse: np.ndarray) -> bool:
    return float(np.isin(parse, PERSON_LABELS).mean()) >= MIN_PERSON


def _largest(mask: np.ndarray) -> np.ndarray:
    """The biggest connected piece of the mask (4-connected), so stray specks are dropped."""
    from collections import deque

    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    best: list[tuple[int, int]] = []
    for sy, sx in zip(*np.nonzero(mask), strict=True):
        if seen[sy, sx]:
            continue
        comp, q = [], deque([(sy, sx)])
        seen[sy, sx] = True
        while q:
            y, x = q.popleft()
            comp.append((y, x))
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        if len(comp) > len(best):
            best = comp
    out = np.zeros_like(mask, dtype=bool)
    if best:
        ys, xs = zip(*best, strict=True)
        out[list(ys), list(xs)] = True
    return out


TOP_LABELS = (UPPER, DRESS)


def _collar_zone(parse: np.ndarray, top: np.ndarray) -> np.ndarray:
    """Just above the top garment (5% of its height), where a band collar sits. A cream collar is
    often parsed as neck or background, not as the garment (21 Nov 2026: the kurta lost its cream
    collar). As wide as the parser's neck label there; without one, the face's lowest rows (chin)
    plus 15%; without a face, the middle 30% of the garment. (A zone of 40% of the garment's width
    took in the plants beside the model's shoulders.)"""
    zone = np.zeros_like(top)
    ys, xs = np.nonzero(top)
    if len(ys) == 0:
        return zone
    y0, height = ys.min(), ys.max() - ys.min()
    x0, x1 = xs.min(), xs.max()
    lo = max(0, int(y0 - height * 0.05))
    _, nx = np.nonzero(parse[lo: y0 + 1] == NECK)
    fy, fx = np.nonzero(parse == FACE)
    if len(nx) >= 20:
        lo_x, hi_x = int(nx.min()), int(nx.max())
    elif len(fy) >= 20:
        low = fy >= fy.max() - (fy.max() - fy.min()) * 0.3
        c0, c1 = fx[low].min(), fx[low].max()
        pad = (c1 - c0) * 0.15
        lo_x, hi_x = int(c0 - pad), int(c1 + pad)
    else:
        mid, half = (x0 + x1) / 2, (x1 - x0) * 0.15
        lo_x, hi_x = int(mid - half), int(mid + half)
    zone[lo: y0 + 1, max(0, lo_x): hi_x + 1] = True
    return zone & ~np.isin(parse, (FACE, HAIR))


def garment_mask(parse: np.ndarray, category: str) -> np.ndarray:
    m = _largest(np.isin(parse, GARMENT_LABELS.get(category, GARMENT_LABELS["upper_body"])))
    # close small holes (embroidery or buttons parsed as something else)
    img = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    return np.asarray(img) > 127


def extract(photo: Image.Image, parse: np.ndarray, category: str, size: tuple[int, int] = (768, 1024),
            matte: np.ndarray | None = None, inpaint=None) -> Image.Image | None:
    """The garment from a model photo, centred on white at `size` (3:4); None when the photo has no
    person (already a flat-lay: use it as it is) or no garment was found.

    The garment's outline (from the parsing), plus the collar zone just above it (a cream band
    collar is often parsed as skin), plus a thin band around it so its edges stay; everything else
    (the model's head, legs, the room and props) is white. For a top the trousers are left out.
    (21 Nov 2026: a crop of the whole photo kept plants and a statue beside the model; the outline
    alone lost the cream collar.) `matte`: the person cut out of the photo (BiRefNet, 0..1, any
    size): only what it keeps can be garment, with its soft edge (22 Nov 2026: leaves of a plant
    behind the shoulder, close to the kurta's own green, stayed along the shoulder and the model drew
    them as green moss; the statue beside the trousers became a grey strip down the leg).
    `inpaint(rgb, mask) -> rgb` (LaMa on the GPU; OpenCV Telea without it): rebuilds the fabric under the
    model's hands and under her long hair lying over the garment (25 Nov 2026)."""
    if not has_person(parse):
        return None
    m = garment_mask(parse, category)
    if m.mean() < 0.02:
        return None
    photo = photo.convert("RGB")
    ph, pw = parse.shape
    hem = None
    if category == "upper_body":  # a top ends at its hem (a statue beside the trousers was parsed as kurta)
        hem = _hem_row(parse, m)
        if hem is not None:
            m[hem:] = False
    protect = np.zeros_like(m)
    if category != "lower_body":  # the collar, but no skin (a bare neck is not a collar)
        top = m & np.isin(parse, TOP_LABELS)
        collar = _collar_zone(parse, top)
        a = np.asarray(photo.resize((pw, ph), Image.BILINEAR)).astype(float)
        collar[collar] = ~_skin_like(a[collar])
        m |= collar
        protect = _collar_area(top, collar)
    # 1 px more all round keeps the garment's own edge (a wider band brought the plants beside it in)
    m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 127
    m &= ~np.isin(parse, (FACE, HAIR))
    if category == "upper_body":
        m &= ~np.isin(parse, (PANTS, SKIRT, LEFT_LEG, RIGHT_LEG))
    # at the photo's own resolution: the garment, minus background caught along its edge
    al = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize(photo.size, Image.BILINEAR)) > 127
    pr = np.asarray(Image.fromarray((protect * 255).astype(np.uint8)).resize(photo.size, Image.NEAREST)) > 127
    al = drop_fringe(np.asarray(photo), al, pr)
    soft = al.astype(np.float32)
    if matte is not None:
        import cv2

        mt = np.clip(cv2.resize(np.asarray(matte, dtype=np.float32), photo.size, interpolation=cv2.INTER_LINEAR), 0, 1)
        if (mt[al] > 0.5).mean() > 0.6:  # a cut-out that lost most of the garment is not used
            # the whole outfit: the person cut-out minus their skin, hair and shoes, with the holes the
            # hands leave rebuilt. 23 Nov 2026: on a dark runway photo the parsing tore the outfit (half a
            # trouser leg and the kurta's hem missing, a white hole where the hand was) and the try-on
            # drew strange trousers from it. A top is this outfit down to its hem, without the bottoms.
            whole = (mt > 0.5) & ~_not_garment(parse, photo)
            # long hair lying over the garment (below the chin, joined to it) is fabric to rebuild, not a
            # gap: 25 Nov 2026, a white notch at the shoulder and dark hair blotches drawn on a kameez
            over = hair_over_garment(parse, photo.size, whole)
            # the model's hands held in front of the garment are fabric to rebuild too, even when the hole
            # they leave is open at one side (2 Dec 2026)
            front = hands_in_front(parse, photo.size, whole)
            if front is not None:
                over = front if over is None else (over | front)
            hide = cv2.resize((parse == HAIR).astype(np.uint8), photo.size, interpolation=cv2.INTER_NEAREST) > 0
            whole, filled = _fill_hand_holes(np.asarray(photo), whole, extra=over, inpaint=inpaint, hide=hide)
            # nothing above the chin is garment (stray hair-edge pixels the cut-out kept drew a dark arc
            # round the head, 25 Nov 2026); the collar starts below it
            face_rows = np.nonzero((parse == FACE).any(axis=1))[0]
            if len(face_rows):
                whole[: round((face_rows.max() + 1) * photo.size[1] / ph)] = False
            if filled is not None:
                photo = Image.fromarray(filled)
            if category == "upper_body":
                bottoms = np.isin(parse, (PANTS, SKIRT, LEFT_LEG, RIGHT_LEG))
                whole &= ~(cv2.resize(bottoms.astype(np.uint8), photo.size, interpolation=cv2.INTER_NEAREST) > 0)
                if hem is not None:
                    whole[round(hem * photo.size[1] / ph):] = False
            if whole.sum() >= 0.9 * al.sum():
                al = whole | (al & (mt > 0.5))
            soft = np.maximum(soft * mt, al * np.maximum(mt, 0.0))
            al &= mt > 0.5
    ys, xs = np.nonzero(al)
    if len(ys) == 0:
        return None
    white = Image.new("RGB", photo.size, (255, 255, 255))
    clean = Image.composite(photo, white, Image.fromarray((soft * 255).round().astype(np.uint8)))
    cut = clean.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    w, h = cut.size
    tw, th = size
    scale = min(tw * 0.94 / w, th * 0.96 / h)
    cut = cut.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    canvas = Image.new("RGB", size, (255, 255, 255))
    canvas.paste(cut, ((tw - cut.width) // 2, (th - cut.height) // 2))
    return canvas


HAT, SUNGLASSES, LEFT_SHOE, RIGHT_SHOE = 1, 3, 9, 10


def _not_garment(parse: np.ndarray, photo: Image.Image) -> np.ndarray:
    """At the photo's size: the model's own head, hair, glasses, bare arms and legs, shoes, and a bare
    neck (the neck label minus anything not skin-coloured, so a band collar stays)."""
    import cv2

    w, h = photo.size
    skin_labels = np.isin(parse, (HAT, HAIR, SUNGLASSES, FACE, LEFT_LEG, RIGHT_LEG, LEFT_SHOE, RIGHT_SHOE,
                                  *ARM_LABELS))
    out = cv2.resize(skin_labels.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
    neck = cv2.resize((parse == NECK).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
    if neck.any():
        px = np.asarray(photo.convert("RGB")).astype(float)
        bare = np.zeros_like(neck)
        bare[neck] = _skin_like(px[neck])
        out |= bare
    return out


def hair_over_garment(parse: np.ndarray, size: tuple[int, int], garment: np.ndarray) -> np.ndarray | None:
    """At the photo's size: the model's hair lying over the garment, i.e. hair below her chin that
    touches the garment, with a margin for loose strands; None when there is none."""
    import cv2

    face_rows = np.nonzero((parse == FACE).any(axis=1))[0]
    if len(face_rows) == 0:
        return None
    hair = parse == HAIR
    hair[: face_rows.max() + 2] = False  # what hangs below the chin
    if not hair.any():
        return None
    w, h = size
    big = cv2.resize(hair.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
    k = max(3, round(0.01 * max(w, h)) | 1)
    near = cv2.dilate(garment.astype(np.uint8), np.ones((3 * k, 3 * k), np.uint8)) > 0
    # each lock of hair that touches the garment, whole (not just its pixels next to the fabric)
    n, comp = cv2.connectedComponents(big.astype(np.uint8), connectivity=8)
    touching = np.unique(comp[big & near])
    touching = touching[touching > 0]
    if len(touching) == 0:
        return None
    over = np.isin(comp, touching)
    if over.sum() < 0.002 * garment.sum():
        return None
    return cv2.dilate(over.astype(np.uint8), np.ones((k, k), np.uint8)) > 0  # its loose strands too


HANDS_FRONT_RING = 0.6  # share of a hand's edge that must be garment for it to lie IN FRONT of the garment


def hands_in_front(parse: np.ndarray, size: tuple[int, int], garment: np.ndarray) -> np.ndarray | None:
    """At the photo's size: the model's bare hands / arms lying in front of the garment (2 Dec 2026, the
    user's black kameez: the model's clasped hands touched the gap between arm and body, so the hole they
    left was not "enclosed", stayed white, and the try-on drew two white blobs on the user, with their
    hoodie showing through). A hand counts when most of its edge (HANDS_FRONT_RING) is garment; hands
    hanging at the sides are edged by background and are left alone. None when there are none."""
    import cv2

    w, h = size
    arms = cv2.resize(np.isin(parse, ARM_LABELS).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
    arms &= ~garment
    if not arms.any():
        return None
    k = max(3, round(0.012 * max(w, h)) | 1)
    n, comp = cv2.connectedComponents(arms.astype(np.uint8), connectivity=8)
    out = np.zeros_like(arms)
    for i in range(1, n):
        part = comp == i
        if part.sum() < 20:
            continue
        ring = (cv2.dilate(part.astype(np.uint8), np.ones((k, k), np.uint8)) > 0) & ~part & ~arms
        if ring.any() and garment[ring].mean() >= HANDS_FRONT_RING:
            out |= part
    return out if out.any() else None


def _rebuild(img: np.ndarray, mask: np.ndarray, inpaint, max_side: int = 1024) -> np.ndarray:
    """`mask` rebuilt by `inpaint` on a crop around it at up to `max_side` px (multiples of 8)."""
    import cv2

    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    pad = max(16, round(0.3 * max(ys.max() - ys.min() + 1, xs.max() - xs.min() + 1)))
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(h, ys.max() + 1 + pad)
    crop, mc = img[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    f = min(1.0, max_side / max(crop.shape[:2]))
    sw, sh = max(8, round(crop.shape[1] * f / 8) * 8), max(8, round(crop.shape[0] * f / 8) * 8)
    small = cv2.resize(crop, (sw, sh), interpolation=cv2.INTER_AREA)
    ms = cv2.resize(mc.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_NEAREST) > 0
    filled = cv2.resize(np.asarray(inpaint(small, ms), dtype=np.uint8), (x1 - x0, y1 - y0), interpolation=cv2.INTER_CUBIC)
    out = img.copy()
    out[y0:y1, x0:x1] = np.where(mc[..., None], filled, crop)
    return out


def _fill_hand_holes(img: np.ndarray, garment: np.ndarray, max_share: float = 0.04,
                     extra: np.ndarray | None = None, inpaint=None, hide: np.ndarray | None = None):
    """The holes a model's hands leave in the garment (each enclosed, at most `max_share` of it), and
    `extra` (her hair lying over it), rebuilt from the fabric around them, so the try-on is never shown
    a white hole or a hair blotch in the kurta (23 / 25 Nov 2026). `inpaint`: LaMa (it continues a
    print; Telea, the fallback, only smears it). `hide`: also hidden from LaMa (all of her hair), so it
    can't copy the hair beside a hole into it. Returns (garment with the holes, the photo with them
    rebuilt or None)."""
    import cv2
    from scipy import ndimage

    holes = ndimage.binary_fill_holes(garment) & ~garment
    if extra is not None:
        holes |= extra & ~garment
    if not holes.any():
        return garment, None
    lab, n = ndimage.label(holes)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    keep = sizes <= max_share * max(1, int(garment.sum()))
    keep[0] = False
    small = keep[lab]
    if extra is not None:
        small |= extra & ~garment  # her hair over the garment, whatever its size
    if not small.any():
        return garment, None
    k = max(5, round(0.012 * max(img.shape[:2])) | 1)  # the hand's own edge pixels too (brown smudges, 23 Nov)
    mask = cv2.dilate(small.astype(np.uint8) * 255, np.ones((k, k), np.uint8))
    if inpaint is not None:
        rebuild_mask = (mask > 0) | (hide if hide is not None else False)
        rebuilt = _rebuild(np.ascontiguousarray(img), rebuild_mask, inpaint)
    else:
        rebuilt = cv2.inpaint(np.ascontiguousarray(img[:, :, ::-1]), mask, 7, cv2.INPAINT_TELEA)[:, :, ::-1]
    out = img.copy()
    grown = mask > 0
    out[grown] = rebuilt[grown]
    return garment | small, np.ascontiguousarray(out)


def _hem_row(parse: np.ndarray, garment: np.ndarray) -> int | None:
    """The first row where trousers, a skirt or legs clearly start below the top garment (at least
    10% of its width): nothing of a top lies below it. None when there are none."""
    top = garment & np.isin(parse, TOP_LABELS)
    ys, xs = np.nonzero(top)
    if len(ys) == 0:
        return None
    low = np.isin(parse, (PANTS, SKIRT, LEFT_LEG, RIGHT_LEG))
    low[: ys.min() + (ys.max() - ys.min()) // 3] = False  # never in the top third (a stray speck)
    counts = low.sum(axis=1)
    rows = np.nonzero(counts >= max(3, 0.1 * (xs.max() - xs.min())))[0]
    return int(rows[0]) + max(2, parse.shape[0] // 100) if len(rows) else None


def _collar_area(top: np.ndarray, collar: np.ndarray) -> np.ndarray:
    """The collar and the top 7% of the garment around the neck: never trimmed as fringe (a cream
    collar on a green kurta differs from it in colour on purpose)."""
    area = collar.copy()
    ys, _ = np.nonzero(top)
    cx = np.nonzero(collar.any(axis=0))[0]
    if len(ys) == 0 or len(cx) == 0:
        return area
    y0, gh = ys.min(), ys.max() - ys.min()
    pad = int((cx.max() - cx.min()) * 0.3)
    area[y0: y0 + int(gh * 0.07) + 1, max(0, cx.min() - pad): cx.max() + pad + 1] = True
    return area


def _chroma(px: np.ndarray) -> np.ndarray:
    """Two colour-direction channels (red-green, yellow-blue), lightness left out: a garment's own
    shadows and highlights stay close to it, a green leaf beside a grey-green kurta does not."""
    px = px.astype(np.float32)
    return np.stack([px[..., 0] - px[..., 1], (px[..., 0] + px[..., 1]) / 2 - px[..., 2]], axis=-1)


def drop_fringe(img: np.ndarray, garment: np.ndarray, protect: np.ndarray | None = None) -> np.ndarray:
    """The garment mask (at the photo's size) without background caught along its edge: in a band
    1.5% of the width wide, pixels whose colour direction is far from the garment's AND matches
    the background just outside it (21 Nov 2026: the parsing called leaves beside the model's
    shoulders kurta, and the try-on drew leaves). A contrast border of the garment itself (a
    maroon hem on a white kurta) matches no background, so it stays."""
    import cv2  # square erosion/dilation in O(1) per pixel (PIL's rank filters took seconds here)

    h, w = garment.shape
    k = max(2, w // 64)

    def morph(m, op, size):
        return op(m.astype(np.uint8), np.ones((size, size), np.uint8)) > 0

    inner = morph(garment, cv2.erode, 4 * k + 1)
    band = garment & ~inner
    ring = morph(garment, cv2.dilate, 4 * k + 1) & ~garment
    if inner.sum() < 100 or ring.sum() < 100:
        return garment
    c = _chroma(img)
    cd = np.hypot(*(c - np.median(c[inner], axis=0)).transpose(2, 0, 1))
    q = np.clip(((c + 256) / 8).astype(int), 0, 63)
    hist = np.zeros((64, 64), dtype=np.float32)
    np.add.at(hist, (q[ring][:, 0], q[ring][:, 1]), 1)
    hist /= ring.sum()
    padded = np.pad(hist, 1)
    near = np.max([padded[1 + dy: 65 + dy, 1 + dx: 65 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)
    background_like = near[q[..., 0], q[..., 1]] >= 0.005
    odd = band & (cd > 25) & background_like
    if protect is not None:
        odd &= ~protect
    kept = garment & ~odd
    opened = morph(morph(kept, cv2.erode, 5), cv2.dilate, 5)  # loose specks go
    out = kept & opened
    if protect is not None:
        out |= garment & protect
    return out


def colour_name(rgb: tuple[float, float, float]) -> str:
    return min(_NAMES, key=lambda n: sum((a - b) ** 2 for a, b in zip(_NAMES[n], rgb, strict=True)))


def collar_colour(photo: Image.Image, parse: np.ndarray, category: str) -> str | None:
    """The collar's colour name when it differs clearly from the garment's own colour, else None.
    Collar = the top 5% of the top garment in its middle third (where a band collar sits), plus the
    collar zone just above it (a collar parsed as skin or background)."""
    if category == "lower_body":
        return None
    top = _largest(np.isin(parse, TOP_LABELS))
    ys, xs = np.nonzero(top)
    if len(ys) < 200:
        return None
    a = np.asarray(photo.convert("RGB").resize((parse.shape[1], parse.shape[0]))).astype(float)
    y_top, bottom = ys.min(), ys.max()
    left, right = xs.min(), xs.max()
    band = top.copy()
    band[:y_top] = False
    band[y_top + max(2, int((bottom - y_top) * 0.05)):] = False
    band |= _collar_zone(parse, top)
    third = (right - left) / 3
    band[:, : int(left + third)] = False
    band[:, int(right - third):] = False
    if band.sum() < 12:
        return None
    px = a[band & ~np.isin(parse, (FACE, HAIR))]
    body = np.median(a[top], axis=0)
    if len(px) < 12:
        return None
    differ = px[np.abs(px - body).max(axis=1) > 45]
    differ = differ[~_skin_like(differ)]
    if len(differ) < max(8, 0.3 * len(px)):  # no clear collar of its own colour
        return None
    collar = np.median(differ, axis=0)
    name, body_name = colour_name(tuple(collar)), colour_name(tuple(body))
    return name if name != body_name else None


def _skin_like(px: np.ndarray) -> np.ndarray:
    """Rows of RGB that look like skin, a beard or its shadow: red-orange (R >= G >= B, hue under
    33 degrees) and not greyish. A neck is not a collar. Cream (hue ~43) and mint are not skin."""
    r, gg, bb = px[:, 0], px[:, 1], px[:, 2]
    mx, mn = px.max(axis=1), px.min(axis=1)
    d = np.maximum(mx - mn, 1e-6)
    hue = 60 * (gg - bb) / d
    return (r >= gg) & (gg >= bb) & (mx - mn > 0) & (hue < 33) & ((mx - mn) / np.maximum(mx, 1) > 0.15)


def with_collar(caption: str, colour: str | None) -> str:
    if not colour or "collar" in caption.lower():
        return caption
    return f"{caption} with {colour} collar"[:120]
