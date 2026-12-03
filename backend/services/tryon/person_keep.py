"""Keep the person: a try-on changes the clothes and nothing else (21 Nov 2026).

The user reported that IDM-VTON slimmed his face, changed his beard and hands, and gave a blurry
768x1024 picture. Cause: the whole photo was shrunk to 768x1024 (1/16 of the pixels of a phone
photo) and the model repaints all of it. Now:

1. zoom_box(): the model works on a 3:4 crop around the garment area only, so the garment gets
   up to ~2x more pixels (sharper fabric, buttons and collars survive).
2. keep_mask(): the face, hair, hat, glasses and both hands are never taken from the model.
3. widen_to_body(): if the model drew the torso narrower than the person's own body, the
   garment rows are widened back (never narrowed), so body size isn't changed.
4. compose(): the generated garment is laid into the ORIGINAL full-resolution photo through the
   garment mask with a soft edge; every other pixel is the user's own.

Pure numpy/PIL (no GPU): unit-tested on the CPU, shipped to the Modal image (modal_app.py).
Label numbers are IDM-VTON's human parsing (ATR, 18 classes), at any resolution.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

# ATR parsing labels
HAT, HAIR, SUNGLASSES, UPPER, SKIRT, PANTS, DRESS, BELT = 1, 2, 3, 4, 5, 6, 7, 8
FACE, LEFT_LEG, RIGHT_LEG, LEFT_ARM, RIGHT_ARM, BAG, SCARF = 11, 12, 13, 14, 15, 16, 17
HEAD_LABELS = (HAT, HAIR, SUNGLASSES, FACE)
CLOTH_LABELS = (UPPER, DRESS, SKIRT, PANTS, SCARF)
ARM_LABELS = (LEFT_ARM, RIGHT_ARM)
NECK = 18  # IDM-VTON's parser adds a neck label; a band collar over the neck is often given it
TOP_GARMENT = (UPPER, DRESS, SCARF)

# OpenPose (COCO-18) keypoints
R_SHOULDER, R_ELBOW, R_WRIST, L_SHOULDER, L_ELBOW, L_WRIST = 2, 3, 4, 5, 6, 7
R_HIP, L_HIP = 8, 11

# Fixes from the 1 Dec 2026 review ("SmartFit Virtual Try-On: Problems, Fixes and Debugging Prompt"), each
# switchable for A/B tests: modal_app.generate(fixes_off=[...]), scripts/tryon_replay.py --off NAME.
#   leak_garment_colour  grey the garment itself has is not the model's leftover mask grey (m12)
#   main_person_only     the paint mask never reaches another person in the photo (w07)
#   trousers_below_top   under a short top over a long kameez: the person's legs in their own trousers,
#                        not a skirt or block (m10, m05)
#   own_sleeves          arms covered in the photo stay covered by the person's own sleeves under a
#                        short-sleeved garment, never bare arms the model invented (w05; the user's
#                        choice, 1 Dec 2026: for everyone, like an inner layer). OFF since 2 Dec 2026: the
#                        user then chose bare arms in their own skin tone (skin_arms) over old sleeves.
#   skin_arms            bare arms the model draws where the photo shows them covered take the person's
#                        own skin colour (their bare hands/arms in the photo, else their face), keeping the
#                        drawn shading (2 Dec 2026; used when own_sleeves is off)
#   keep_face_cover      a face mask, niqab or the hijab round the face (parsed as a scarf, above the
#                        shoulders) is the user's own, never repainted (m06, found in the 1 Dec GPU check)
#   bottom_colour        the outfit's colour named for its lower piece too ("loose baggy black shalwar"):
#                        a product photo that shows only the kameez left the model to guess, and it drew a
#                        black suit's shalwar white (m06, 1 Dec GPU check). OFF until a GPU run confirms it.
#   garment_tone         the drawn garment's lightness and fold contrast brought to the product photo's (the
#                        model draws black fabric darker and flatter than it is: folds and the line between
#                        sleeve and body disappear; the user's black sweatshirt, 1 Dec 2026)
FIXES = {"leak_garment_colour": True, "main_person_only": True, "trousers_below_top": True, "own_sleeves": False,
         "keep_face_cover": True, "bottom_colour": False, "garment_tone": True, "skin_arms": True}


def skin_match(o: np.ndarray, src: np.ndarray, region: np.ndarray, ref: np.ndarray) -> np.ndarray | None:
    """`o` with the colour inside `region` moved to the skin colour the photo `src` shows in `ref`
    (2 Dec 2026, fix "skin_arms"). The drawn arm's own shading stays: only its median lightness and hue
    move (LAB), with a soft edge. None when either side has too few pixels to judge."""
    import cv2

    if region.sum() < 200 or ref.sum() < 80:
        return None
    lab_o = cv2.cvtColor(np.ascontiguousarray(o), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_s = cv2.cvtColor(np.ascontiguousarray(src), cv2.COLOR_RGB2LAB).astype(np.float32)
    target = np.median(lab_s[ref], axis=0)
    drawn = np.median(lab_o[region], axis=0)
    shift = target - drawn
    if np.abs(shift).max() < 2:  # already the person's tone
        return None
    h, w = region.shape
    soft = cv2.GaussianBlur(region.astype(np.float32), (0, 0), max(1.0, w / 500))[..., None]
    moved = np.clip(lab_o + shift * soft, 0, 255).astype(np.uint8)
    return cv2.cvtColor(moved, cv2.COLOR_LAB2RGB)


def fix_on(name: str, off: tuple[str, ...] | list[str] | set[str] = ()) -> bool:
    return FIXES.get(name, False) and name not in off


MAX_ZOOM = 2.2  # the crop is at least 1/2.2 of the photo's height
ZOOM_MARGIN = 0.1  # space around the garment area (share of its height)
NARROWER = 0.95  # widen a row only when the model drew it below 95% of the body's width
MAX_WIDEN = 1.25

# The garment's 2x enlargement (modal_app._upscale): Real-ESRGAN mixed with a plain resize, then a light
# sharpen. 21 Nov 2026: 65% Real-ESRGAN, so fine embroidery didn't turn into "bubble wrap". 25 Nov 2026
# (the user: "don't make the outfit blur"): more of Real-ESRGAN and a light unsharp mask.
OLD_SHARP_SHARE = 0.65  # results made before 25 Nov 2026 (their replay files)
SHARP_SHARE = 0.85
UNSHARP = (1.4, 45, 3)  # radius (px), percent, threshold


def finish_upscale(soft: Image.Image, esr: Image.Image, share: float = SHARP_SHARE,
                   unsharp: tuple[float, int, int] | None = UNSHARP) -> Image.Image:
    """The 2x garment picture: `esr` (Real-ESRGAN) mixed with `soft` (a plain LANCZOS resize, same
    size) at `share`, then a light unsharp mask (None: none)."""
    out = Image.blend(soft.convert("RGB"), esr.convert("RGB"), share)
    if unsharp:
        out = out.filter(ImageFilter.UnsharpMask(radius=unsharp[0], percent=unsharp[1], threshold=unsharp[2]))
    return out


def esr_from(sharp: Image.Image, soft: Image.Image, share: float = OLD_SHARP_SHARE) -> Image.Image:
    """Real-ESRGAN's own picture back from a saved mix (sharp = share*esr + (1-share)*soft), for replays."""
    s, o = np.asarray(sharp, dtype=np.float32), np.asarray(soft.convert("RGB"), dtype=np.float32)
    return Image.fromarray(np.clip((s - (1 - share) * o) / share, 0, 255).round().astype(np.uint8))


def zoom_box(mask: np.ndarray, aspect: float = 3 / 4) -> tuple[float, float, float, float] | None:
    """(x0, y0, x1, y1) as fractions of the photo: a 3:4 window around the mask (the area the
    model may paint) with a margin, at least 1/MAX_ZOOM of the photo's height. None: no zoom
    worth doing (the garment area already fills most of the photo)."""
    ys, xs = np.nonzero(mask > 0)
    if len(ys) == 0:
        return None
    h, w = mask.shape
    y0, y1, x0, x1 = ys.min() / h, (ys.max() + 1) / h, xs.min() / w, (xs.max() + 1) / w
    pad = (y1 - y0) * ZOOM_MARGIN
    y0, y1 = max(0.0, y0 - pad * 1.6), min(1.0, y1 + pad)  # more room above: chin, neck and collar
    bh = max(y1 - y0, 1 / MAX_ZOOM)
    if bh >= 0.85:
        return None
    # width in photo fractions so the window is 3:4 in pixels
    bw = bh * h * aspect / w
    need = (x1 - x0) * (1 + 2 * ZOOM_MARGIN)
    if need > bw:  # the garment is wide (arms out): grow the window, keep 3:4
        bh, bw = min(1.0, bh * need / bw), need
        if bh >= 0.85:
            return None
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    bx0 = min(max(0.0, cx - bw / 2), max(0.0, 1 - bw))
    by0 = min(max(0.0, cy - bh / 2), max(0.0, 1 - bh))
    return bx0, by0, min(1.0, bx0 + bw), min(1.0, by0 + bh)


def to_pixels(box: tuple[float, float, float, float], size: tuple[int, int]) -> tuple[int, int, int, int]:
    w, h = size
    return round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)


def _disk(shape: tuple[int, int], cx: float, cy: float, r: float) -> np.ndarray:
    yy, xx = np.ogrid[: shape[0], : shape[1]]
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def hand_mask(keypoints: np.ndarray, parse: np.ndarray, strict: bool = False) -> np.ndarray:
    """Both hands: past each wrist, along the forearm, on the arm/skin pixels of the parsing.
    keypoints: (18, 2) in the parse map's pixels (0, 0 = not found). `strict`: only the arm/skin
    pixels (when DensePose's hands are there too; otherwise unlabelled pixels past the wrist count,
    which kept a patch of the old jeans' shadow under a hand, 21 Nov 2026)."""
    out = np.zeros(parse.shape, dtype=bool)
    skin = np.isin(parse, ARM_LABELS)
    yy, xx = np.ogrid[: parse.shape[0], : parse.shape[1]]
    for elbow, wrist in ((R_ELBOW, R_WRIST), (L_ELBOW, L_WRIST)):
        e, wr = keypoints[elbow], keypoints[wrist]
        if not wr.any():
            continue
        if e.any():
            d = wr - e
            fore = float(np.hypot(*d)) or 1.0
        else:  # no elbow: point the hand down
            d, fore = np.array([0.0, 1.0]) * parse.shape[0] * 0.08, parse.shape[0] * 0.08
        centre = wr + d * 0.38
        region = _disk(parse.shape, centre[0], centre[1], fore * 0.42) | _disk(parse.shape, wr[0], wr[1], fore * 0.1)
        # the hand itself, never the sleeve: arm/skin pixels, or anything past the wrist that
        # isn't clothing (a hand over the trousers is parsed oddly)
        past = ((xx - wr[0]) * d[0] + (yy - wr[1]) * d[1]) > 0
        out |= region & (skin if strict else (skin | (past & ~np.isin(parse, CLOTH_LABELS))))
    return out


def face_cover(parse: np.ndarray, keypoints: np.ndarray | None) -> np.ndarray:
    """What the parsing calls a scarf and reaches above the shoulders: a face mask, a niqab, a hijab (all of
    it, with its drape over the chest: cut at the shoulders it left a straight seam across the new top, w05).
    1 Dec 2026, m06: a white surgical mask was parsed as a scarf, so it was in the area to repaint, and the
    model drew a see-through mask with a beard under it. Empty without both shoulders."""
    from scipy import ndimage

    out = np.zeros(parse.shape, dtype=bool)
    if keypoints is None or len(keypoints) <= L_SHOULDER:
        return out
    kp = np.asarray(keypoints, dtype=float)
    if not (kp[R_SHOULDER].any() and kp[L_SHOULDER].any()):
        return out
    line = int(min(kp[R_SHOULDER][1], kp[L_SHOULDER][1]))
    lab, n = ndimage.label(parse == SCARF)
    if n == 0 or line <= 0:
        return out
    high = np.unique(lab[:line][lab[:line] > 0])
    return np.isin(lab, high)


def keep_mask(parse: np.ndarray, keypoints: np.ndarray | None = None, hands: np.ndarray | None = None,
              off: tuple[str, ...] = ()) -> np.ndarray:
    """What must stay the user's own pixels: head (face, beard, hair, hat, glasses) and hands.
    `hands`: DensePose's hand surfaces at the parse map's size, grown a pixel, where the parsing
    sees no clothing. They follow the body, not colours (21 Nov 2026: the edge of a fist came out
    as wall; telling it by colour kept bits of a brown t-shirt next to brown skin)."""
    keep = np.isin(parse, HEAD_LABELS)
    dense = hands is not None and hands.shape == parse.shape and hands.any()
    if keypoints is not None and len(keypoints) >= 8:
        keep |= hand_mask(np.asarray(keypoints, dtype=float), parse, strict=dense)
    if dense:  # the hand's surface where the parsing sees no clothing: never a sleeve's cuff over the
        # wrist (DensePose finds the hand under a long sleeve too; 21 Nov 2026 the old black cuffs stayed)
        keep |= _grow(hands, 1) & ~np.isin(parse, CLOTH_LABELS)
    keep |= feet_mask(parse, keypoints)
    if fix_on("keep_face_cover", off):
        keep |= face_cover(parse, keypoints)
    return fill_holes(keep)


def fill_holes(mask: np.ndarray, max_share: float = 0.003) -> np.ndarray:
    """`mask` with its small enclosed holes filled (each at most `max_share` of the picture). 22 Nov
    2026: the parsing read a patch on the back of a hand as the t-shirt, so the kept hand had a hole,
    the model's tiny patch there was dropped and the rebuilt wall showed as a white spot on the hand."""
    from scipy import ndimage

    holes = ndimage.binary_fill_holes(mask) & ~mask
    if not holes.any():
        return mask
    lab, n = ndimage.label(holes)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    small = sizes <= max_share * mask.size
    small[0] = False
    return mask | small[lab]


# the person's own clothes the new garment replaces, by IDM-VTON category
REPLACED = {
    "upper_body": (UPPER, DRESS, SCARF),
    "dresses": (UPPER, DRESS, SKIRT, PANTS, SCARF),
    "lower_body": (PANTS, SKIRT),
}


def _grow(m: np.ndarray, px: int) -> np.ndarray:
    size = 2 * px + 1
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(size))) > 127


def smooth_up(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """A low-resolution mask (bool or 0..1) at `size` (w, h) as 0..1 with smooth edges: resized
    linearly, then blurred over about half a source pixel. `smooth_up(m, size) > 0.5` is the same
    shape with a clean outline (22 Nov 2026: masks made at 384x512 and blown up 4x pixel by pixel
    left stair-stepped edges at the wrists, the hands and the hem)."""
    import cv2

    w, h = size
    src = mask.astype(np.float32)
    if src.shape == (h, w):
        return src
    up = cv2.resize(src, (w, h), interpolation=cv2.INTER_LINEAR)
    sigma = 0.5 * max(w / src.shape[1], h / src.shape[0])
    if sigma > 0.6:
        up = cv2.GaussianBlur(up, (0, 0), sigma)
    return np.clip(up, 0, 1)


LONG_TOP_WORDS = ("kameez", "kurta", "kurti", "lawn", "khaddar", "karandi", "cambric", "chikankari", "jacquard",
                  "frock", "tunic", "angrakha", "piece", "pc ")


def long_top(caption: str, category: str) -> bool:
    """An Eastern top that is worn long (a kameez or kurti reaches the knee): its try-on may paint
    down to the knees (23 Nov 2026: a woman's own long kameez stayed below a new lawn shirt like a skirt)."""
    text = f" {caption.lower()} "
    return category == "upper_body" and any(w in text for w in LONG_TOP_WORDS)


def knee_row(keypoints: np.ndarray | None, shape: tuple[int, int]) -> int | None:
    """The row of the knees in the parse map (COCO-18 points 9 and 12), else hips + 0.55 of the
    hip-to-shoulder height; None without hips."""
    if keypoints is None or len(keypoints) < 13:
        return None
    kp = np.asarray(keypoints, dtype=float)
    knees = [kp[i][1] for i in (9, 12) if kp[i].any()]
    if knees:
        return int(min(shape[0] - 1, max(knees)))
    hips = [kp[i][1] for i in (R_HIP, L_HIP) if kp[i].any()]
    shoulders = [kp[i][1] for i in (R_SHOULDER, L_SHOULDER) if kp[i].any()]
    if not hips:
        return None
    hip = max(hips)
    return int(min(shape[0] - 1, hip + 0.55 * (hip - min(shoulders)) if shoulders else hip + shape[0] * 0.15))


# an outfit whose lower piece covers the legs (shalwar, trousers, gharara, a floor-length dress)
BOTTOM_WORDS = ("shalwar", "salwar", "shalwaar", "trouser", "pant", "pajama", "pyjama", "gharara", "sharara",
                "palazzo", "culotte", "lehenga", "lehnga", "churidar", "dhoti", "piece", "pc ", "pcs", "suit",
                "co-ord", "coord", "jumpsuit", "maxi", "gown", "abaya", "anarkali", "peshwas", "kaftan", "saree", " sari ")
LEG_FLARE = 0.05  # room beside the legs for a wide shalwar or gharara (share of the picture's width)


def has_bottom(text: str, garment_parse: np.ndarray | None = None) -> bool:
    """A full outfit that covers the legs, from its name / caption, else from the product photo's
    parsing: trousers or a skirt and hardly any bare leg (24 Nov 2026: a kameez with a gharara on a
    woman with bare legs came out as a kameez with the gharara's pleats squeezed in as a fringe,
    because the model was never allowed to paint the legs)."""
    t = f" {text.lower()} "
    if any(w in t for w in BOTTOM_WORDS):
        return True
    if garment_parse is None:
        return False
    bottom = float(np.isin(garment_parse, (SKIRT, PANTS)).mean())
    legs = float(np.isin(garment_parse, (LEFT_LEG, RIGHT_LEG)).mean())
    return bottom >= 0.02 and legs < 0.25 * bottom


# The lower piece's own cut (24 Nov 2026: a gharara came out as straight trousers). Words in the
# product's name -> its shape: how much room beside the legs, as a share of the picture's width, from
# the hips (t = 0) to the ankles (t = 1); the knee is at about t = 0.5.
BOTTOM_CUTS: tuple[tuple[str, str], ...] = (
    ("gharara", r"\bghara+ra"), ("sharara", r"\bshara+ra"), ("lehenga", r"\blehe?nga|\bghagra|\blehnga"),
    ("saree", r"\bsaree|\bsari\b"),
    ("palazzo", r"\bpalazzo|\bculottes?|\bwide[- ]leg"), ("shalwar", r"\bshal?wa+r|\bsalwar|\bdhoti|\bpatiala"),
    ("straight", r"\bcigarette|\bstraight (pants?|trousers?)|\bpajama|\bpyjama|\bchuridar|\btrousers?\b|\bpants?\b"),
)
BOTTOM_CAPTIONS = {
    "gharara": "gharara pants fitted to the knee with a wide gathered flare below the knee",
    "sharara": "sharara pants flared wide from the hips",
    "lehenga": "full flared lehenga skirt to the ankles",
    "saree": "saree draped as a long straight skirt to the ankles with the pallu over the shoulder",
    "palazzo": "wide straight palazzo pants",
    "shalwar": "loose baggy shalwar gathered at the ankle",
    "straight": "straight trousers",
}


def bottom_type(text: str) -> str | None:
    """The lower piece's cut named in a product name or caption, or None."""
    import re

    t = text.lower()
    return next((kind for kind, rx in BOTTOM_CUTS if re.search(rx, t)), None)


BOTTOM_NOUNS = {"gharara": "gharara", "sharara": "sharara", "lehenga": "lehenga", "saree": "saree",
                "palazzo": "palazzo", "shalwar": "shalwar", "straight": "trousers"}
COLOUR_WORDS = ("black", "white", "off white", "off-white", "navy", "blue", "red", "maroon", "green", "olive",
                "grey", "gray", "brown", "beige", "cream", "pink", "peach", "purple", "mustard", "yellow",
                "orange", "teal", "khaki", "charcoal", "golden", "silver", "ivory")


def outfit_colour(caption: str) -> str | None:
    """The first colour word of a caption ("black exclusive kameez shalwar" -> "black")."""
    import re

    t = caption.lower()
    hits = [(m.start(), c) for c in COLOUR_WORDS for m in [re.search(r"\b" + re.escape(c) + r"\b", t)] if m]
    return min(hits)[1] if hits else None


def bottom_caption(caption: str, kind: str | None, off: tuple[str, ...] = ()) -> str:
    """The caption with the cut spelled out for the model (once); with the fix "bottom_colour", in the
    outfit's own colour."""
    words = BOTTOM_CAPTIONS.get(kind or "")
    if not words or words in caption:
        return caption
    colour = outfit_colour(caption) if fix_on("bottom_colour", off) else None
    if colour:
        noun = BOTTOM_NOUNS[kind]
        words = words.replace(noun, f"{colour} {noun}", 1)
        if words in caption:
            return caption
    return f"{caption}, {words}"


def _flare(kind: str | None, t: float) -> float:
    """Room beside the legs (share of the width) at t = 0 (hips) .. 1 (ankles)."""
    if kind == "gharara":  # fitted to the knee, then a wide flare (0.22 drew only a mild one, 24 Nov 2026)
        return 0.03 if t < 0.45 else 0.03 + 0.30 * min(1.0, (t - 0.45) / 0.45)
    if kind == "sharara":  # flared from the hips
        return 0.06 + 0.14 * t
    if kind == "lehenga":  # an A-line skirt
        return 0.08 + 0.16 * t
    if kind == "saree":  # a wrapped drape: close to the legs, a little wider at the hem
        return 0.04 + 0.05 * t
    if kind == "palazzo":  # wide, straight down
        return 0.10
    if kind == "straight":
        return 0.02
    return LEG_FLARE + 0.03 * t  # a shalwar, or a cut that isn't named: baggy, a little wider below


def leg_area(parse: np.ndarray, keypoints: np.ndarray | None, bottom: str | None = None) -> np.ndarray:
    """For a full outfit with trousers: from the hips to the ankles, across the legs and the gap
    between them, with room beside them shaped for the lower piece's own cut (`bottom`, bottom_type),
    so the model can draw a shalwar, gharara or sharara over bare legs too. The feet stay the
    person's own (feet_mask)."""
    out = np.zeros(parse.shape, dtype=bool)
    if keypoints is None or len(keypoints) <= L_ANKLE:
        return out
    kp = np.asarray(keypoints, dtype=float)
    hips = [kp[i][1] for i in (R_HIP, L_HIP) if kp[i].any()]
    if not hips:
        return out
    h, w = parse.shape
    ankles = [kp[i][1] for i in (R_ANKLE, L_ANKLE) if kp[i].any()]
    start = int(min(hips))
    end = min(h - 1, int(max(ankles))) if ankles else h - 1
    left, right = _row_extents(np.isin(parse, (UPPER, DRESS, SKIRT, PANTS, BELT, LEFT_LEG, RIGHT_LEG)))
    span = max(1, end - start)
    for y in range(start, end + 1):
        if left[y] >= 0:
            pad = round(_flare(bottom, (y - start) / span) * w)
            out[y, max(0, left[y] - pad):min(w, right[y] + pad + 1)] = True
    return out


def paint_mask(mask: np.ndarray, parse: np.ndarray, category: str, keep: np.ndarray,
               long_sleeve: bool = False, down_to: int | None = None) -> np.ndarray:
    """IDM-VTON's mask, grown to cover ALL of the person's own clothes being replaced (21 Nov 2026:
    thin edges of the old jeans and t-shirt were left outside it and showed as ghost outlines), and
    for a long-sleeved garment the bare forearms too (so the sleeve can reach the wrist). Never the
    head or the hands. `mask` and `parse` at the same size."""
    old = np.isin(parse, REPLACED.get(category, REPLACED["upper_body"]))
    grown = mask | _grow(old, max(2, parse.shape[0] // 128))
    if long_sleeve and category != "lower_body":
        grown |= np.isin(parse, ARM_LABELS)
    if down_to is not None and category == "upper_body":
        # a long top: everything worn on the body down to the knees may be painted (the old kameez's
        # lower half parsed as a skirt, trousers or jeans under it), within the body's own width
        body = np.isin(parse, (UPPER, DRESS, SKIRT, PANTS, LEFT_LEG, RIGHT_LEG))
        rows = np.zeros_like(body)
        top = int(np.argmax(np.isin(parse, (UPPER, DRESS)).any(axis=1))) if np.isin(parse, (UPPER, DRESS)).any() else 0
        rows[top:down_to + 1] = True
        grown |= _grow(body & rows, max(2, parse.shape[0] // 128))
    return grown & ~keep


MAIN_PERSON_ROOM = 1 / 24  # the garment may reach this share of the height beyond the person's outline


def main_person(parse: np.ndarray) -> np.ndarray | None:
    """The person being dressed, at the parse size, grown by MAIN_PERSON_ROOM (room for a longer sleeve
    or a wider hem): the largest parsed region (1 Dec 2026, w07: a man standing behind her was parsed
    too, OpenPose picked HIM, and the model drew a sleeve and a raised arm over him). None when nothing
    is parsed."""
    from scipy import ndimage

    body = parse > 0
    if not body.any():
        return None
    lab, n = ndimage.label(_grow(body, 1))  # a pixel's crack in the parsing doesn't split the person
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    sizes[0] = 0
    return _grow(lab == int(np.argmax(sizes)), max(2, round(parse.shape[0] * MAIN_PERSON_ROOM)))


OTHER_PERSON_SHARE = 0.01  # parsed pixels outside the main person (share of the picture) that count


def others_in_photo(parse: np.ndarray, mine: np.ndarray) -> bool:
    """Someone (or something parsed as clothing or skin) besides the main person."""
    return float(((parse > 0) & ~mine).mean()) >= OTHER_PERSON_SHARE


def isolate(img: Image.Image, mine: np.ndarray) -> Image.Image:
    """`img` with everything outside the main person (`mine`, any size) blurred flat, so the pose and
    body models (OpenPose, DensePose) see one person only. The model itself still gets the real photo."""
    m = smooth_up(mine, img.size)[..., None]
    flat = np.asarray(img.convert("RGB").filter(ImageFilter.GaussianBlur(max(img.size) / 20)), dtype=np.float32)
    src = np.asarray(img.convert("RGB"), dtype=np.float32)
    return Image.fromarray(np.clip(src * m + flat * (1 - m), 0, 255).round().astype(np.uint8))


def model_mask(paint: np.ndarray, keep: np.ndarray, size: tuple[int, int] = (768, 1024),
               round_px: float = 2.5) -> np.ndarray:
    """The area the model may paint, at its own size, with a smooth outline: `paint` (384x512) grown
    two pixels, then rounded over about `round_px` of its pixels, never into what is kept. IDM-VTON
    draws a sleeve right up to the edge of its mask, so a stair-stepped mask (the parsing's blocks,
    grown by a square) gave a stair-stepped sleeve (22 Nov 2026)."""
    import cv2

    up = smooth_up(_grow(paint, 2), size)
    up = cv2.GaussianBlur(up, (0, 0), round_px * size[1] / paint.shape[0])
    return (up > 0.45) & ~(smooth_up(keep, size) > 0.5)


def match_colours(gen: Image.Image, orig: Image.Image, untouched: np.ndarray) -> Image.Image:
    """The model shifts colours a little everywhere (its image is re-drawn); bring the generated
    picture back to the photo's own colours, measured where nothing was meant to change
    (`untouched`, any size). Avoids a visible band where a repainted background meets the real one."""
    g = np.asarray(gen.convert("RGB")).astype(np.float32)
    o = np.asarray(orig.convert("RGB").resize(gen.size, Image.BILINEAR)).astype(np.float32)
    m = np.asarray(Image.fromarray((untouched * 255).astype(np.uint8)).resize(gen.size, Image.NEAREST)) > 127
    if m.sum() < 500:
        return gen
    out = g.copy()
    for c in range(3):
        gm, gs = g[..., c][m].mean(), g[..., c][m].std() + 1e-3
        om, os_ = o[..., c][m].mean(), o[..., c][m].std() + 1e-3
        scale = float(np.clip(os_ / gs, 0.85, 1.15))
        out[..., c] = (g[..., c] - gm) * scale + om
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def holes(paint: np.ndarray, orig_parse: np.ndarray, keep: np.ndarray) -> np.ndarray:
    """Everything the old clothes (and the body under them) covered inside the painted area, grown a
    little: rebuilt from the photo's own surroundings before the new garment is laid on top, so
    neither the model's guessed background (plain wall over a window grille) nor a fringe of the old
    clothes (a brown edge of the old t-shirt at the shoulders, 21 Nov 2026) can show."""
    old = paint & (orig_parse > 0) & ~keep
    grow = max(2, orig_parse.shape[0] // 128)
    return _grow(old, grow) & ~keep


LEFT_SHOE, RIGHT_SHOE = 9, 10
PLATE_GROW = 0.012  # the person outline is grown by 1.2% of the photo's height before rebuilding


def plate_person(parse: np.ndarray) -> np.ndarray:
    """What the clean plate rebuilds away: the whole person except the shoes. The shoes stay as
    they are, so where the old trousers covered the top of a shoe the rebuild continues the shoe
    instead of smearing it into the ground (22 Nov 2026)."""
    return (parse > 0) & ~np.isin(parse, (LEFT_SHOE, RIGHT_SHOE))


def telea(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """OpenCV's Telea inpainting (the fallback when no inpainting model is loaded): RGB uint8 in and
    out, `mask` uint8/bool at the same size, nonzero = rebuild."""
    import cv2

    m = (np.asarray(mask) > 0).astype(np.uint8) * 255
    return cv2.inpaint(np.ascontiguousarray(rgb[:, :, ::-1]), m, 5, cv2.INPAINT_TELEA)[:, :, ::-1]


def clean_plate(img: Image.Image, person: np.ndarray, inpaint=None, max_side: int = 1024,
                grow: float = PLATE_GROW) -> Image.Image:
    """The photo with the person rebuilt away from the true background around them; outside the
    (grown) person it is the photo itself. `person` at any size (e.g. plate_person of the 384x512
    parsing), taken to the photo's resolution with a smooth outline and grown by `grow` x height,
    so the soft edge of the old clothes is inside it (22 Nov 2026: a 384x512 outline left the dark
    edge of the old t-shirt and the blue of the jeans outside, and the rebuild smeared them into
    the wall and the ground as grey bands). `inpaint(rgb, mask) -> rgb` rebuilds a crop around the
    person at up to `max_side` px: LaMa on the GPU (modal_app.py), Telea otherwise. Only used where
    the old clothes were and the new garment isn't (`holes`)."""
    import cv2

    src = img.convert("RGB")
    if not person.any():
        return src
    w, h = src.size
    m = smooth_up(person, (w, h)) > 0.5
    g = max(2, round(h * grow))
    m = cv2.dilate(m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * g + 1, 2 * g + 1))) > 0
    ys, xs = np.nonzero(m)
    pad = round(0.06 * h)  # background around the person for the rebuild to read
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(h, ys.max() + 1 + pad)
    arr = np.asarray(src)
    crop, mc = arr[y0:y1, x0:x1], m[y0:y1, x0:x1]
    ch, cw = crop.shape[:2]
    f = min(1.0, max_side / max(ch, cw))
    sw, sh = max(8, round(cw * f / 8) * 8), max(8, round(ch * f / 8) * 8)  # LaMa wants multiples of 8
    small = cv2.resize(crop, (sw, sh), interpolation=cv2.INTER_AREA)
    ms = cv2.resize(mc.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_LINEAR) > 0
    filled = np.asarray((inpaint or telea)(small, ms), dtype=np.uint8)
    up = cv2.resize(filled, (cw, ch), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    a = cv2.GaussianBlur(mc.astype(np.float32), (0, 0), 1.5)[..., None]
    out = arr.copy()
    out[y0:y1, x0:x1] = np.clip(up * a + crop.astype(np.float32) * (1 - a), 0, 255).round().astype(np.uint8)
    return Image.fromarray(out)


def lay_holes(img: Image.Image, plate: Image.Image, mask: np.ndarray, keep: np.ndarray | None = None) -> Image.Image:
    """`img` with the clean plate laid in where `mask` (any size) says, with a soft edge that
    never reaches into `keep` (the head and hands stay the photo's own, to their last pixel)."""
    src = img.convert("RGB")
    w, h = src.size
    if not mask.any():
        return src
    m = Image.fromarray((smooth_up(mask, src.size) * 255).round().astype(np.uint8))
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(max(1.0, max(w, h) / 900))), dtype=np.float32)
    if keep is not None:
        m = np.where(smooth_up(keep, src.size) > 0.5, 0, m)
    return Image.composite(plate.convert("RGB").resize(src.size), src, Image.fromarray(m.round().astype(np.uint8)))


def detail_box(gen_parse: np.ndarray) -> tuple[float, float, float, float] | None:
    """A zoom window on the top garment (kurta, kameez, shirt) and its sleeves of a full-length
    result: for a suit the first pass draws the whole body, so the top is small and its details
    (collar, buttons, embroidery) are lost; a second pass in this window draws them at about twice
    the size (21 Nov 2026). None when the top already fills most of the photo."""
    top = np.isin(gen_parse, TOP_GARMENT)
    if top.mean() < 0.01:
        return None
    arms_by_it = np.isin(gen_parse, ARM_LABELS) & _grow(top, max(2, gen_parse.shape[0] // 64))
    return zoom_box(top | arms_by_it)


DETAIL_MIN_GAIN = 1.3  # the close-up must show the top at least 1.3x bigger than the first pass did


def detail_gain(first_box: tuple[int, int, int, int] | None, detail_px: tuple[int, int, int, int],
                size: tuple[int, int]) -> float:
    """How much bigger the close-up pass draws the top than the first pass (window heights)."""
    h1 = (first_box[3] - first_box[1]) if first_box else size[1]
    return h1 / max(1, detail_px[3] - detail_px[1])


def to_whole(gen_parse: np.ndarray, keep: np.ndarray, alpha: Image.Image, box: tuple[int, int, int, int],
             size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray, Image.Image]:
    """A zoomed first pass in the whole picture's frame, for the close-up pass (25 Nov 2026: full
    outfits whose first pass was zoomed never got a close-up of the top). `gen_parse`/`keep` are the
    window's maps (parse size), `alpha` the window's weight (window pixels), `box` the window in
    pixels of the picture (`size`). Returns the parse and keep at parse size of the whole picture
    (outside the window: background, and kept, so nothing there is redrawn) and alpha at `size`."""
    ph, pw = gen_parse.shape
    W, H = size
    x0, y0, x1, y1 = box
    sx0, sy0 = round(x0 * pw / W), round(y0 * ph / H)
    sx1, sy1 = max(sx0 + 1, round(x1 * pw / W)), max(sy0 + 1, round(y1 * ph / H))
    parse = np.zeros_like(gen_parse)
    parse[sy0:sy1, sx0:sx1] = np.asarray(
        Image.fromarray(gen_parse.astype(np.uint8)).resize((sx1 - sx0, sy1 - sy0), Image.NEAREST))
    kept = np.ones(gen_parse.shape, dtype=bool)
    kept[sy0:sy1, sx0:sx1] = np.asarray(
        Image.fromarray(keep.astype(np.uint8) * 255).resize((sx1 - sx0, sy1 - sy0), Image.NEAREST)) > 127
    a = Image.new("L", size, 0)
    a.paste(alpha.convert("L").resize((x1 - x0, y1 - y0), Image.BILINEAR), (x0, y0))
    return parse, kept, a


def detail_fixed(gen_parse: np.ndarray, keep: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    """For the detail pass, in its window (384x512): everything it must NOT redraw. It may only
    redraw what the first pass drew as the top garment, its sleeves and collar (neck), never the
    user's own face or hands (`keep`) and never the trousers (21 Nov 2026: free to repaint near
    the hands, the detail pass left white halos and spots on them)."""
    allowed = _grow(np.isin(gen_parse, (*TOP_GARMENT, *ARM_LABELS, NECK)), max(2, gen_parse.shape[0] // 128)) & ~keep
    return ~window(allowed, box)


def top_alpha(gen_parse: np.ndarray, keep: np.ndarray, alpha: Image.Image, hold: np.ndarray | None = None) -> Image.Image:
    """Where the first pass laid in the top garment (its sleeves and collar too), as a weight at
    alpha's size: for the detail pass this is taken back to the clean background first, so no edge
    of the first pass's top is left beside the second's (21 Nov 2026: a dark arc above the shoulder
    and a grey strip down the sleeve). `hold` (0..1 at alpha's size): what the detail pass will not
    redraw (its own kept parts); never taken back, or the bare wall would show there (white
    'bracelets' at the wrists, 21 Nov 2026)."""
    top = _grow(np.isin(gen_parse, (*TOP_GARMENT, *ARM_LABELS, NECK)), max(2, gen_parse.shape[0] // 128)) & ~keep
    m = Image.fromarray((top * 255).astype(np.uint8)).resize(alpha.size, Image.BILINEAR)
    a = np.asarray(alpha, dtype=np.float32) * (np.asarray(m, dtype=np.float32) / 255)
    if hold is not None:
        a *= 1 - np.clip(hold, 0, 1)
    return Image.fromarray(a.round().astype(np.uint8))


def place(mask: np.ndarray, box: tuple[int, int, int, int], size: tuple[int, int]) -> np.ndarray:
    """A window's mask (any size) put back into the whole picture: 0..1 at `size` (w, h), the
    mask resized into `box` (pixels), 0 elsewhere."""
    out = np.zeros((size[1], size[0]), dtype=np.float32)
    x0, y0, x1, y1 = box
    m = Image.fromarray((mask * 255).astype(np.uint8)).resize((x1 - x0, y1 - y0), Image.BILINEAR)
    out[y0:y1, x0:x1] = np.asarray(m, dtype=np.float32) / 255
    return out


def window(mask: np.ndarray, box: tuple[float, float, float, float], size: tuple[int, int] = (384, 512)) -> np.ndarray:
    """The part of `mask` inside `box` (fractions), resized to `size` (w, h)."""
    h, w = mask.shape
    x0, y0, x1, y1 = round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)
    part = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8))
    return np.asarray(part.resize(size, Image.NEAREST)) > 127


def _row_extents(region: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per row: leftmost and rightmost True column (-1 where the row is empty)."""
    any_ = region.any(axis=1)
    left = np.where(any_, region.argmax(axis=1), -1)
    right = np.where(any_, region.shape[1] - 1 - region[:, ::-1].argmax(axis=1), -1)
    return left, right


BODY_ROOM = 1.06  # the person's outline is at most their DensePose body this much wider


def body_scale(orig_parse: np.ndarray, gen_parse: np.ndarray, rows: tuple[int, int] | None = None,
               body: np.ndarray | None = None) -> np.ndarray:
    """Per row, how much wider the generated body must be to match the person's own (1.0 = leave
    it). Both are measured as the outline of clothes AND arms: 24 Nov 2026, a long coat's sleeves (arms
    inside, parsed as clothing) against a tee's bare arms read as a 25% slimmer body, and a tee was
    stretched 25% wide. `body` (DensePose's body surface at the parse size): a loose garment in the
    photo is not the body, so the person's width is never taken as more than that body + BODY_ROOM.
    Smoothed, never below 1."""
    h = orig_parse.shape[0]
    outline = (*CLOTH_LABELS, *ARM_LABELS)
    o_l, o_r = _row_extents(np.isin(orig_parse, outline))
    g_l, g_r = _row_extents(np.isin(gen_parse, outline))
    b_l, b_r = _row_extents(body) if body is not None and body.shape == orig_parse.shape else (None, None)
    scale = np.ones(h)
    lo, hi = rows if rows else (0, h)
    for y in range(lo, hi):
        if o_l[y] < 0 or g_l[y] < 0:
            continue
        ow, gw = o_r[y] - o_l[y] + 1, g_r[y] - g_l[y] + 1
        if b_l is not None and b_l[y] >= 0:
            ow = min(ow, (b_r[y] - b_l[y] + 1) * BODY_ROOM + 2)
        if gw < ow * NARROWER:
            scale[y] = min(ow / max(gw, 1), MAX_WIDEN)
    k = max(3, h // 25)
    smooth = np.convolve(np.pad(scale, k, mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    return np.maximum(smooth, 1.0)


def widen_to_body(gen: Image.Image, gen_parse: np.ndarray, scale: np.ndarray) -> Image.Image:
    """Widen each generated row about its torso centre by `scale` (rows at 1.0 untouched)."""
    if np.all(scale <= 1.001):
        return gen
    a = np.asarray(gen.convert("RGB"))
    h, w = a.shape[:2]
    ph = gen_parse.shape[0]
    g_l, g_r = _row_extents(np.isin(gen_parse, CLOTH_LABELS))
    out = a.copy()
    xs = np.arange(w)
    for y in range(h):
        py = min(ph - 1, y * ph // h)
        s = scale[py]
        if s <= 1.001 or g_l[py] < 0:
            continue
        cx = (g_l[py] + g_r[py]) / 2 * w / gen_parse.shape[1]
        src = np.clip(cx + (xs - cx) / s, 0, w - 1)
        i0 = np.floor(src).astype(int)
        i1 = np.minimum(i0 + 1, w - 1)
        f = (src - i0)[:, None]
        out[y] = (a[y, i0] * (1 - f) + a[y, i1] * f).astype(np.uint8)
    return Image.fromarray(out)


def drop_islands(a: np.ndarray, share: float = 0.15) -> np.ndarray:
    """The weight `a` (0..1) without the loose pieces of the model's drawing that are not joined to the
    garment (23 Nov 2026: dark scraps of a sleeve floated beside the wrists, cut off from the arm by the
    kept hands). Thin bridges are opened first; a piece is kept if it is at least `share` of the
    largest one (both sleeves, the trousers of a suit stay); the rest goes back to the photo."""
    import cv2

    h, w = a.shape
    k = max(3, round(max(h, w) / 300) | 1)
    solid = cv2.morphologyEx((a > 0.5).astype(np.uint8), cv2.MORPH_OPEN,
                             cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(solid, 8)
    if n <= 2:
        return a
    areas = stats[1:, cv2.CC_STAT_AREA]
    big = np.flatnonzero(areas >= share * areas.max()) + 1
    kept = np.isin(lab, big).astype(np.uint8)
    reach = cv2.dilate(kept, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3 * k, 3 * k)))  # its own soft edge stays
    return a * cv2.GaussianBlur(reach.astype(np.float32), (0, 0), 1.0)


MATTE_SIDE = 1024  # BiRefNet's input (square)
MATTE_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
MATTE_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def matte_input(img: Image.Image) -> np.ndarray:
    """A picture as BiRefNet (the person cut-out, modal_app.py) takes it: 1x3x1024x1024 float32."""
    x = np.asarray(img.convert("RGB").resize((MATTE_SIDE, MATTE_SIDE), Image.LANCZOS), dtype=np.float32) / 255
    return ((x - MATTE_MEAN) / MATTE_STD).transpose(2, 0, 1)[None].astype(np.float32)


def matte_output(raw: np.ndarray) -> np.ndarray:
    """BiRefNet's raw output (1x1xHxW logits) as a 0..1 cut-out, HxW."""
    o = np.asarray(raw, dtype=np.float32).reshape(raw.shape[-2:])
    return 1 / (1 + np.exp(-np.clip(o, -40, 40)))


def matte_agrees(matte: np.ndarray, gen_parse: np.ndarray, need: float = 0.85) -> bool:
    """The cut-out may decide where the generated picture shows only if it covers the garment the
    parsing found (well inside its edge): a cut-out that lost part of the garment (a white kurta on a
    white wall, say) is not used, and the parsing decides as before."""
    import cv2

    core = ~_grow(~np.isin(gen_parse, CLOTH_LABELS), 3)
    if core.sum() < 50:
        return False
    small = cv2.resize(np.asarray(matte, dtype=np.float32), (gen_parse.shape[1], gen_parse.shape[0]),
                       interpolation=cv2.INTER_LINEAR)
    return float((small[core] > 0.5).mean()) >= need


def blend_alpha(paint: np.ndarray, keep: np.ndarray, size: tuple[int, int], feather: float = 0.004,
                person: np.ndarray | None = None, gen: Image.Image | None = None,
                base: Image.Image | None = None, never: np.ndarray | None = None,
                matte: np.ndarray | None = None, beyond: np.ndarray | None = None) -> Image.Image:
    """The weight of the generated picture, at `size`: the painted area (with `person`: only where
    the generated picture has a person, so background the model repainted is the user's own again)
    minus what is kept.

    * Against the background the edge is soft (feather = share of the longer side); with `gen` and
      `base` (the generated picture and what lies under it), each pixel of that soft strip shows
      the garment only where it looks more like the garment beside it than like the background,
      so the model's grey glow or shadow around the garment never shows.
    * Against what is kept (face, beard, hands) the edge is hard: the generated garment reaches the
      kept part and blends into it within about a pixel inside it. (21 Nov 2026: a soft edge there
      let the clean background show through as a white rim around the hands and under the beard.)"""
    m = paint.copy()
    if person is not None and matte is None:
        m &= person
    m |= keep & _grow(m, 3)  # no dip along the edges of what is kept
    alpha = Image.fromarray((smooth_up(m, size) * 255).round().astype(np.uint8))
    radius = max(1.0, max(size) * feather)
    a = np.asarray(alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255
    if matte is not None:
        # the person cut out of the generated picture (BiRefNet, 22 Nov 2026): its edge is the
        # garment's own, at full detail, and the model's grey 'shadow' on the wall beside shoulders
        # and sleeves is background to it (the parsing counted parts of that shadow as garment)
        import cv2

        # a line a couple of pixels thin is never garment: the model's stray line on the ground beside
        # a trouser leg was cut out with the person (22 Nov 2026)
        mt = cv2.morphologyEx(np.asarray(matte, dtype=np.float32), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        if beyond is not None:
            # the soft fade at the edge of the painted area only where the photo's own person goes on
            # past it (jeans below a new top: no seam); against the background the edge is crisp, or
            # an arm drawn up to that edge was half faded into the wall (22 Nov 2026, a white smear)
            cont = smooth_up(_grow(beyond & ~m, 6), size)
            a = smooth_up(m, size) * (1 - cont) + a * cont
        a = a * np.clip(cv2.resize(mt, size, interpolation=cv2.INTER_LINEAR), 0, 1)
    elif gen is not None and base is not None:
        import cv2

        g = np.asarray(gen.convert("RGB").resize(size, Image.BILINEAR), dtype=np.float32)
        b = np.asarray(base.convert("RGB").resize(size, Image.BILINEAR), dtype=np.float32)
        # each pixel of the soft strip goes to whichever it is closer to: the garment's own colour
        # just inside the edge, or the background under it. The model's soft grey shadow beside a
        # garment differs from the wall, but less than from the garment (21 Nov 2026: a stepped
        # grey band along the shoulders).
        # the garment's colour is read well inside its edge (the parsing often counts the shadow in)
        e = 2 * int(np.ceil(radius * 2)) + 1
        core = cv2.erode((a >= 0.98).astype(np.uint8), np.ones((e, e), np.uint8)).astype(np.float32)
        r = max(3.0, radius * 3)
        den = cv2.GaussianBlur(core, (0, 0), r)
        local = cv2.GaussianBlur(g * core[..., None], (0, 0), r) / np.maximum(den, 1e-3)[..., None]
        d_g = cv2.GaussianBlur(np.abs(g - local).mean(axis=2), (0, 0), 1.5)
        d_b = cv2.GaussianBlur(np.abs(g - b).mean(axis=2), (0, 0), 1.5)
        band = (a > 0.02) & (a < 0.98)
        pick = np.where(den > 0.02, np.clip(0.5 + (d_b - d_g) / 40, 0, 1), 0)
        a = np.where(band, pick, a)
    a = drop_islands(a)
    # what is kept: shrunk a pixel, so its edge is the generated garment's, blending inward
    k = smooth_up(keep, size) > 0.5
    k = Image.fromarray((k * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))
    k = np.asarray(k.filter(ImageFilter.GaussianBlur(max(0.6, max(size) / 2000))), dtype=np.float32) / 255
    if never is not None and never.any():  # e.g. the model's leftover mask grey (grey_leak)
        import cv2

        a = a * (1 - smooth_up(_grow(never, 1), size))
        # next to it, a sliver only a few pixels thin is its darker outer edge, not garment (a line on
        # the ground beside a trouser leg, 22 Nov 2026)
        ks = max(3, round(max(size) / 240) | 1)  # 9 px at 2048
        near = smooth_up(_grow(never, 3), size) > 0.05
        a = np.where(near, cv2.morphologyEx(a.astype(np.float32), cv2.MORPH_OPEN,
                                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ks, ks))), a)
    return Image.fromarray((np.clip(a * (1 - k), 0, 1) * 255).round().astype(np.uint8))


LEAK_GARMENT_SHARE = 0.05  # a grey this share of the product photo has is the garment's own colour


def garment_has_colour(garment: Image.Image, lab_colour: np.ndarray) -> float:
    """Share of the product photo's garment pixels of about this colour (Lab, 0..255 as OpenCV): the
    same hue within 3 units and a lightness within 45 (the model draws a light stripe in shade)."""
    import cv2

    g = np.asarray(garment.convert("RGB").resize((96, 128), Image.BILINEAR))
    cloth = g.astype(np.float32).mean(axis=2) < 235
    if not cloth.any():
        return 0.0
    lab = cv2.cvtColor(g, cv2.COLOR_RGB2LAB).astype(np.float32)
    near = (np.hypot(lab[..., 1] - lab_colour[1], lab[..., 2] - lab_colour[2]) < 3) & \
        (np.abs(lab[..., 0] - lab_colour[0]) < 45)
    return float((near & cloth).sum() / cloth.sum())


def drop_garment_greys(leak: np.ndarray, gen: Image.Image, garment: Image.Image) -> np.ndarray:
    """`leak` (grey_leak at gen's size) without the patches whose colour the garment itself has (1 Dec
    2026, m12: a grey-green striped polo's light stripes, drawn in shade, were read as the model's
    leftover grey, and the rebuilt background showed through as a beige band across the chest). On 17
    saved try-ons the real leftover grey matched at most 1.9% of its garment, m12's stripes 8.7%."""
    import cv2
    from scipy import ndimage

    lab_c, n = ndimage.label(leak)
    if n == 0:
        return leak
    lab = cv2.cvtColor(np.asarray(gen.convert("RGB").resize((leak.shape[1], leak.shape[0]), Image.BILINEAR)),
                       cv2.COLOR_RGB2LAB).astype(np.float32)
    out = leak.copy()
    for i in range(1, n + 1):
        part = lab_c == i
        if garment_has_colour(garment, np.median(lab[part], axis=0)) >= LEAK_GARMENT_SHARE:
            out &= ~part
    return out


def grey_leak(gen: Image.Image, garment: Image.Image, paint: np.ndarray,
              size: tuple[int, int] | None = None, off: tuple[str, ...] = ()) -> np.ndarray:
    """Where the model left IDM-VTON's mask grey (the area it must redraw is handed to it as flat
    mid-grey, 127, and where it settles on background it sometimes keeps that grey; the parsing then
    takes the grey for clothing: 21 Nov 2026, a 60 px grey band beside the shoulders). Flat,
    colourless pixels near 127 inside the painted area, at the size of `paint`. Nothing when the
    garment itself is mostly neutral grey (then grey is the garment's own colour). Call it before
    match_colours (which moves the grey). `size` (w, h): find it at that size instead (the model's own
    768x1024: 22 Nov 2026, found at 384x512 its edge was stepped and a grey outline was left).
    """
    h, w = paint.shape if size is None else (size[1], size[0])
    if paint.shape != (h, w):
        paint = smooth_up(paint, (w, h)) > 0.5
    s = max(1, round(h / 512))  # the patch filters are sized for 512 rows
    g = np.asarray(gen.convert("RGB").resize((w, h), Image.BILINEAR), dtype=np.float32)

    def neutral_grey(x: np.ndarray, spread: float) -> np.ndarray:
        v = x.mean(axis=-1)
        return (np.abs(x[..., 0] - x[..., 1]) < 8) & (np.abs(x[..., 1] - x[..., 2]) < 8) & (np.abs(v - 127) < spread)

    gar = np.asarray(garment.convert("RGB").resize((96, 128), Image.BILINEAR), dtype=np.float32)
    cloth = gar.mean(axis=2) < 235  # the garment on its white background
    if cloth.sum() and neutral_grey(gar[cloth], 35).mean() > 0.15:
        return np.zeros_like(paint)
    import cv2

    v = g.mean(axis=2)
    k = 4 * s + 1
    mean = cv2.blur(v, (k, k))
    flat = np.sqrt(np.maximum(cv2.blur(v * v, (k, k)) - mean * mean, 0)) < 4
    leak = neutral_grey(g, 25) & flat & paint
    # only patches, not single specks (a grey button, a shadow fold)
    patches = Image.fromarray((leak * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(2 * s + 1))
    patches = np.asarray(patches.filter(ImageFilter.MaxFilter(4 * s + 1))) > 127
    # the flat patches are seeds: grey joined to them is the same leftover even where the model shaded
    # it a little (22 Nov 2026: the shaded middle of a grey strip beside a trouser leg stayed as a bar)
    from scipy import ndimage

    lab, _ = ndimage.label(patches | (neutral_grey(g, 45) & paint))
    ids = np.unique(lab[patches])
    patches = np.isin(lab, ids[ids > 0])
    # its soft rim, where the grey fades into the wall or the garment, is still the model's grey (a
    # grey outline was left round the patch); never the white of a wall or a garment beside it
    rim = _grow(patches, 3 * s) & neutral_grey(g, 85) & ~patches
    found = (patches | rim) & paint
    if fix_on("leak_garment_colour", off):
        found = drop_garment_greys(found, gen.resize((w, h), Image.BILINEAR), garment)
    return found


def lay_layer(canvas: Image.Image, plate: Image.Image, box: tuple[int, int, int, int] | None, work: Image.Image,
              out: Image.Image, garment: Image.Image, gen_parse: np.ndarray, orig_parse: np.ndarray,
              keep: np.ndarray, paint: np.ndarray, upscale, matte: np.ndarray | None = None,
              fake: np.ndarray | None = None, off: tuple[str, ...] = (),
              ) -> tuple[Image.Image, np.ndarray, Image.Image, Image.Image, Image.Image]:
    """Everything after the model has drawn one pass: the generated window `out` (768x1024, already
    widened to the body; `gen_parse` its parsing at 384x512) laid into `canvas` (full resolution;
    `box` the window in its pixels, None = all of it). `work` is the window the model was given,
    `orig_parse` its parsing, `keep`/`paint` (384x512) what is kept and what the model was allowed
    to paint, `plate` the clean background, `upscale(img) -> img` the 2x sharpening, `matte` the
    person cut out of `out` (0..1, any size; used only when it covers the parsed garment), `fake`
    (parse size) limbs the model invented, laid in as the clean background like its grey. Pure CPU
    apart from `upscale`, so a pass saved on the GPU can be laid again on a PC
    (scripts/tryon_replay.py). Returns (picture, gen_parse without the grey leak, colour-matched
    out, alpha, base)."""
    if matte is not None and not matte_agrees(matte, gen_parse):
        print("cut-out disagrees with the parsing: the parsing decides")
        matte = None
    leak = grey_leak(out, garment, paint, size=out.size, off=off)  # the model's leftover mask grey is background
    if fake is not None and fake.any():  # limbs the person doesn't have (invented_limbs): background too
        leak = leak | (smooth_up(fake, (leak.shape[1], leak.shape[0])) > 0.5)
    gen_parse = np.where(smooth_up(leak, (paint.shape[1], paint.shape[0])) > 0.5, 0, gen_parse)
    out = match_colours(out, work, ~paint)  # the photo's own colours where nothing changed
    bx = box or (0, 0, *canvas.size)
    sharp = upscale(out)
    gaps = holes(paint, orig_parse, keep)
    size = (bx[2] - bx[0], bx[3] - bx[1])
    base = canvas.copy()
    if matte is not None:
        import cv2

        alpha = blend_alpha(paint, keep, size, never=leak, matte=matte, beyond=orig_parse > 0)
        # the clean background only where the new picture has no person (and a band round its edge):
        # under jeans the new top doesn't cover, the photo's own jeans, so the edge of the painted area
        # blends jeans into jeans, not into the wall (22 Nov 2026, a grey haze over a waistband). The
        # model's grey (and the sliver beside it) is not person, or the old jeans showed through there.
        ph, pw = paint.shape
        core = cv2.resize(np.asarray(matte, dtype=np.float32), (pw, ph), interpolation=cv2.INTER_AREA) > 0.5
        core &= ~_grow(smooth_up(leak, (pw, ph)) > 0.05, 4)
        gaps &= _grow(~core, 3)  # i.e. minus the core shrunk 3 px: plate stays under its soft edge
        base.paste(lay_holes(canvas.crop(bx), plate.crop(bx), gaps, keep), bx[:2])
    else:
        base.paste(lay_holes(canvas.crop(bx), plate.crop(bx), gaps, keep), bx[:2])
        alpha = blend_alpha(paint, keep, size, person=_grow(gen_parse > 0, 1), gen=sharp, base=base.crop(bx),
                            never=leak)
    return compose(base, sharp, alpha, box), gen_parse, out, alpha, base


def merge_detail(pass1: Image.Image, pass2: Image.Image, canvas2: Image.Image, alpha2: Image.Image,
                 box: tuple[int, int, int, int], matte2: np.ndarray | None = None) -> Image.Image:
    """The close-up second pass laid over the first. Its canvas (`canvas2`) had the first pass's top taken
    back to the clean wall, so no edge of it shows beside the new one; but over the PERSON (the second
    pass's own cut-out `matte2`, in `box`) the second pass must blend into the first pass, never into the
    wall or the old clothes (23 Nov 2026: a straight-edged block of bare wall beside a leg, the old brown
    t-shirt in specks round a hand). Exactly: pass2 = a2*gen + (1-a2)*canvas2, and over the person the
    canvas becomes pass1, so the result is pass2 + (1-a2)*person*(pass1 - canvas2)."""
    import cv2

    W, H = pass1.size
    x0, y0, x1, y1 = box
    a2 = np.zeros((H, W), np.float32)
    a2[y0:y1, x0:x1] = cv2.resize(np.asarray(alpha2, np.float32) / 255, (x1 - x0, y1 - y0))
    person = np.zeros((H, W), np.float32)
    if matte2 is not None:
        m = np.asarray(matte2, np.float32)
        person[y0:y1, x0:x1] = cv2.resize(m / 255 if m.max() > 1.5 else m, (x1 - x0, y1 - y0))
    else:
        person[y0:y1, x0:x1] = 1
    w = ((1 - a2) * np.clip(person, 0, 1))[..., None]
    p1, c2 = np.asarray(pass1, np.float32), np.asarray(canvas2, np.float32)
    out = np.asarray(pass2, np.float32) + w * (p1 - c2)
    return Image.fromarray(np.clip(out, 0, 255).round().astype(np.uint8))


def compose(original: Image.Image, generated: Image.Image, alpha: Image.Image,
            box: tuple[int, int, int, int] | None = None) -> Image.Image:
    """The original photo with the generated pixels laid in where alpha says, inside `box`
    (the zoomed crop, in the original's pixels; None = the whole photo)."""
    out = original.convert("RGB").copy()
    x0, y0, x1, y1 = box if box else (0, 0, *out.size)
    region = (x1 - x0, y1 - y0)
    gen = generated.convert("RGB").resize(region, Image.LANCZOS)
    a = alpha.resize(region, Image.BILINEAR)
    base = out.crop((x0, y0, x1, y1))
    out.paste(Image.composite(gen, base, a), (x0, y0))
    return out


def hair_spill(parse: np.ndarray, img: Image.Image) -> np.ndarray:
    """The parsing labelled HAIR where it is really the person's own top showing between long hair over
    the shoulders (23 Nov 2026: blue patches of an old t-shirt stayed at the collar, kept as hair).
    Hair pixels below the top of the garment whose colour is close to the garment's and not to the
    hair's own (read above the shoulders) are relabelled as the garment. Returns the new parse map."""
    import cv2

    hair = parse == HAIR
    top = np.isin(parse, TOP_GARMENT)
    if hair.sum() < 50 or top.sum() < 200:
        return parse
    lab = cv2.cvtColor(np.asarray(img.convert("RGB").resize((parse.shape[1], parse.shape[0]), Image.BILINEAR)),
                       cv2.COLOR_RGB2LAB).astype(np.float32)
    first = int(np.argmax(top.any(axis=1)))
    head_hair = hair.copy()
    head_hair[first:] = False
    if head_hair.sum() < 30:
        return parse
    hair_ref = np.median(lab[head_hair], axis=0)
    top_ref = np.median(lab[top], axis=0)
    by_light = np.linalg.norm(hair_ref[1:] - top_ref[1:]) < 12  # both colourless (white top, dark hair)
    if by_light and abs(top_ref[0] - hair_ref[0]) < 60:  # and as dark as each other: can't tell them apart
        return parse
    low = hair.copy()
    low[:max(0, first - round(0.03 * parse.shape[0]))] = False  # the collar starts a little above the parsed top
    # colour only (a, b), not brightness: the shirt between the strands is in the hair's shadow
    d_hair = np.linalg.norm(lab[..., 1:] - hair_ref[1:], axis=2)
    d_top = np.linalg.norm(lab[..., 1:] - top_ref[1:], axis=2)
    # how much of each pixel is the top's colour, on the line from the hair's colour to the top's
    # (strands over the shirt blend the two)
    sl = slice(0, 1) if by_light else slice(1, 3)  # brightness for a white top under dark hair, else colour
    ab, h_ab, t_ab = lab[..., sl], hair_ref[sl], top_ref[sl]
    d_hair = np.linalg.norm(ab - h_ab, axis=2)
    d_top = np.linalg.norm(ab - t_ab, axis=2)
    span = t_ab - h_ab
    share = ((ab - h_ab) @ span) / max(float(span @ span), 1e-6)
    spill = low & (share > (0.5 if by_light else 0.35)) & (d_hair > (25 if by_light else 10))         & (d_top < 2.5 * np.linalg.norm(span))
    spill = cv2.morphologyEx(spill.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    if not spill.any():
        return parse
    out = parse.copy()
    out[spill] = UPPER
    return out


SHOE_LABELS = (9, 10)
LEG_LABELS = (LEFT_LEG, RIGHT_LEG)
R_ANKLE, L_ANKLE = 10, 13


def feet_mask(parse: np.ndarray, keypoints: np.ndarray | None) -> np.ndarray:
    """Shoes, and bare feet below the ankles: never redrawn (23 Nov 2026: socks were invented on bare
    feet in sandals under new jeans)."""
    keep = np.isin(parse, SHOE_LABELS)
    if keypoints is not None and len(keypoints) > L_ANKLE:
        kp = np.asarray(keypoints, dtype=float)
        ankles = [kp[i][1] for i in (R_ANKLE, L_ANKLE) if kp[i].any()]
        if ankles:
            below = np.zeros_like(keep)
            below[int(min(ankles) + 0.01 * parse.shape[0]):] = True
            keep |= below & np.isin(parse, LEG_LABELS)
    return keep


OWN_SLEEVES_MIN = 0.006  # of the picture: less than this of bare arm over a sleeve is left alone
TONE_FLAT = 0.75  # the drawing's fold contrast below this share of the product's: it is brought up
TONE_MAX_GAIN = 2.2  # at most this much more fold contrast
TONE_MEAN_SHARE = 0.6  # this share of the lightness gap to the product is closed (the scene's light stays)


def _fold_contrast(lab_l: np.ndarray, mask: np.ndarray, size: float) -> float:
    """Spread of the band-pass lightness (folds, seams, the sleeve's edge; not fine texture or flat
    shading) inside `mask`; `size` = the picture's height in pixels, the filters scale with it."""
    import cv2

    fine, broad = 3 * size / 1024, 25 * size / 1024
    band = cv2.GaussianBlur(lab_l, (0, 0), fine) - cv2.GaussianBlur(lab_l, (0, 0), broad)
    return float(band[mask].std()) if mask.sum() > 50 else 0.0


def garment_tone(out: np.ndarray, region: np.ndarray, garment: Image.Image) -> np.ndarray:
    """The drawn garment (`region` at out's size) with its lightness and fold contrast brought towards the
    product photo's garment (1 Dec 2026: a black sweatshirt came out near pure black with half the product's
    fold contrast, so it looked painted on, no line between the sleeves and the body). Lightness only (Lab
    L); colour stays. Nothing when the drawing is already about as contrasty as the product."""
    import cv2

    g = np.asarray(garment.convert("RGB").resize((384, 512), Image.BILINEAR))
    cloth = g.astype(np.float32).mean(axis=2) < 235  # the garment on its white background
    cloth = cv2.erode(cloth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0  # never its anti-aliased edge
    if cloth.sum() < 500 or region.sum() < 500:
        return out
    gl = cv2.cvtColor(g, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    lab = cv2.cvtColor(out, cv2.COLOR_RGB2LAB).astype(np.float32)
    ol = lab[..., 0]
    want, have = _fold_contrast(gl, cloth, 512), _fold_contrast(ol, region, out.shape[0])
    if have <= 0 or have >= TONE_FLAT * want:
        return out
    gain = min(TONE_MAX_GAIN, want / have)
    broad = cv2.GaussianBlur(ol, (0, 0), 25 * out.shape[0] / 1024)
    # only ever lifted: a product shot on a dark backdrop reads darker than it is, and darker black loses
    # the very folds this is for (m06)
    shift = max(0.0, TONE_MEAN_SHARE * (float(gl[cloth].mean()) - float(ol[region].mean())))
    new = broad + (ol - broad) * gain + shift  # the folds stretched about the smooth shading, then lifted
    soft = cv2.GaussianBlur(region.astype(np.float32), (0, 0), max(1.0, out.shape[0] / 400))
    lab[..., 0] = np.clip(ol * (1 - soft) + new * soft, 0, 255)
    toned = cv2.cvtColor(lab.round().astype(np.uint8), cv2.COLOR_LAB2RGB)
    # outside the garment (and its soft edge) every pixel stays exactly as drawn (the Lab round trip is lossy)
    return np.where((soft > 1e-3)[..., None], toned, out)


def fix_generated(out: Image.Image, work: Image.Image, gen_parse: np.ndarray, orig_parse: np.ndarray,
                  paint: np.ndarray, category: str, garment: Image.Image | None = None,
                  report: set[str] | None = None, keypoints: np.ndarray | None = None,
                  long_garment: bool = False, off: tuple[str, ...] = ()) -> tuple[Image.Image, int]:
    """Corrections to the model's drawing before it is laid into the photo (23 Nov 2026, from an
    evaluation on 28 real photos). All maps at the parse size (384x512); `out`/`work` at any size.

    1. Hair the model invented where there was none (long hair drawn over a shoulder): rebuilt from
       the drawing around it.
    2. A top tried on: where the person's own trousers were, only the new top (and arms) may show;
       anything else the model drew there (bare legs, the product photo's white trousers) goes back
       to the person's own trousers.
    3. A short top over a long kameez: the trousers the model draws where the kameez was take the
       colour of the person's own trousers (it drew them grey under a blue shalwar).
    4. With `garment`: patches in a colour the product photo doesn't have (foreign_patches) are
       rebuilt from the fabric around them.
    6. A short top over a long one with no trousers of the person's in the photo: their own long
       top stays below it ("layered" is added to `report`).
    7. (1 Dec 2026, fix "trousers_below_top", needs `keypoints`) with their trousers in the photo,
       whatever the model drew under the short top in the trousers' own width (trouser_band), a skirt
       too, takes their trousers' colour; beside it, the caller lays in the background. Never for a
       `long_garment` (long_top: its lower half may be parsed as a skirt).
    8. (1 Dec 2026, fix "own_sleeves") bare arms drawn where the photo shows the arms covered: the
       person's own sleeves stay there, under the new garment's (short) sleeves ("own_sleeves" is added
       to `report`). Arms bare in the photo are drawn as before.
    Returns (the corrected drawing, how many parse pixels were changed)."""
    import cv2

    w, h = out.size
    o = np.asarray(out.convert("RGB")).copy()
    src = np.asarray(work.convert("RGB").resize((w, h), Image.BILINEAR))
    up = lambda m: cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0  # noqa: E731
    changed = 0
    hh, ww = gen_parse.shape
    redrawn = np.abs(np.asarray(out.convert("RGB").resize((ww, hh), Image.BILINEAR), np.float32)
                     - np.asarray(work.convert("RGB").resize((ww, hh), Image.BILINEAR), np.float32)).sum(axis=2) > 40
    if garment is not None:
        # only what the model drew differently from the photo, and for a top only the top
        judged = paint & redrawn
        if category == "upper_body":
            judged &= np.isin(gen_parse, TOP_GARMENT)
        alien = foreign_patches(out, garment, gen_parse, judged)
        drawn_top = max(1, int(np.isin(gen_parse, (*TOP_GARMENT, SKIRT, PANTS)).sum()))
        if alien.sum() > 0.06 * drawn_top:  # the whole garment a shade off is a colour shift, not a blob
            alien[:] = False
        if alien.any():
            k = max(5, round(0.01 * max(w, h)) | 1)
            m = cv2.dilate(up(alien).astype(np.uint8) * 255, np.ones((k, k), np.uint8))
            o = cv2.inpaint(np.ascontiguousarray(o[:, :, ::-1]), m, 9, cv2.INPAINT_TELEA)[:, :, ::-1].copy()
            changed += int(alien.sum())
    invented = paint & (gen_parse == HAIR) & (orig_parse != HAIR)
    if invented.any():  # only hair cut off from the person's own (their long hair drawn a little differently stays)
        from scipy import ndimage

        own_hair = cv2.dilate((orig_parse == HAIR).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        lab_h, n_h = ndimage.label(invented)
        touching = np.unique(lab_h[own_hair & invented])
        invented &= ~np.isin(lab_h, touching[touching > 0])
    if invented.sum() > 20:
        m = cv2.dilate(up(invented).astype(np.uint8) * 255, np.ones((7, 7), np.uint8))
        o = cv2.inpaint(np.ascontiguousarray(o[:, :, ::-1]), m, 7, cv2.INPAINT_TELEA)[:, :, ::-1].copy()
        changed += int(invented.sum())
    # 5. bare skin the model invented over the person's own clothes (a midriff under a cropped tee, on
    #    someone wearing a long top and a hijab): their own clothes stay there, like layering
    #    Skin = this person's own skin colour (face and arms in the photo), and a colour the product
    #    photo doesn't have (a beige or peach garment is never taken for skin)
    lab_o = cv2.cvtColor(np.asarray(Image.fromarray(o).resize((ww, hh), Image.BILINEAR)), cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_s = cv2.cvtColor(np.asarray(work.convert("RGB").resize((ww, hh), Image.BILINEAR)), cv2.COLOR_RGB2LAB).astype(np.float32)
    own_skin = np.isin(orig_parse, (FACE, *ARM_LABELS))
    pal = garment_palette(garment) if garment is not None else None
    bare = np.zeros_like(paint)
    if own_skin.sum() > 100 and pal is not None:
        ref = np.median(lab_s[own_skin][:, 1:], axis=0)
        like_skin = np.linalg.norm(lab_o[..., 1:] - ref, axis=2) < 8
        qa, qb = (lab_o[..., 1] // 4).astype(int).clip(0, 63), (lab_o[..., 2] // 4).astype(int).clip(0, 63)
        bare = (paint & redrawn & like_skin & ~pal[qa, qb] & np.isin(orig_parse, CLOTH_LABELS)
                & ~np.isin(gen_parse, (*TOP_GARMENT, *ARM_LABELS, FACE, HAIR, NECK)))
    bare = cv2.morphologyEx(bare.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    if bare.sum() > 0.002 * bare.size:
        m = up(cv2.dilate(bare.astype(np.uint8), np.ones((5, 5), np.uint8)))
        o[m] = src[m]
        changed += int(bare.sum())
    if garment is not None and fix_on("garment_tone", off):
        # 9. (1 Dec 2026) the garment's lightness and folds as the product photo shows them (garment_tone)
        drawn_garment = paint & np.isin(gen_parse, (*TOP_GARMENT, SKIRT, PANTS) if category == "dresses"
                                        else (PANTS, SKIRT) if category == "lower_body" else TOP_GARMENT)
        if drawn_garment.sum() > 500:
            toned = garment_tone(o, up(drawn_garment), garment)
            if toned is not o:
                o = np.ascontiguousarray(toned)
                changed += int(drawn_garment.sum())
                if report is not None:
                    report.add("toned")
    if category in ("upper_body", "dresses") and fix_on("own_sleeves", off):
        sleeves = paint & np.isin(gen_parse, ARM_LABELS) & np.isin(orig_parse, CLOTH_LABELS)
        # with the drawn arm's soft edge, but never over the new garment itself
        sleeves = _grow(sleeves, 2) & paint & np.isin(orig_parse, CLOTH_LABELS) & ~np.isin(
            gen_parse, (*TOP_GARMENT, FACE, HAIR, NECK))
        sleeves = cv2.morphologyEx(sleeves.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        # a real pair of bare arms is 1.4-6.3% of the picture (w05, m05, m10, m12); a long-sleeved shirt's
        # odd arm-labelled pixels by the hands at most 0.3% (w07, w11): left as they are
        if sleeves.sum() > OWN_SLEEVES_MIN * sleeves.size:
            soft = cv2.GaussianBlur(cv2.resize(sleeves.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR),
                                    (0, 0), max(1.0, w / 400))[..., None]
            o = np.clip(o * (1 - soft) + src * soft, 0, 255).round().astype(np.uint8)
            changed += int(sleeves.sum())
            if report is not None:
                report.add("own_sleeves")
    elif category in ("upper_body", "dresses") and fix_on("skin_arms", off):
        # 10. (2 Dec 2026) the bare arms drawn over covered arms in the person's own skin tone
        drawn_arms = paint & np.isin(gen_parse, ARM_LABELS) & np.isin(orig_parse, CLOTH_LABELS)
        if drawn_arms.sum() > OWN_SLEEVES_MIN * drawn_arms.size:
            own_bare = np.isin(orig_parse, ARM_LABELS) & ~paint  # hands / bare arms the photo shows
            ref = own_bare if own_bare.sum() > 150 else (orig_parse == FACE)
            toned = skin_match(o, src, up(drawn_arms), up(ref))
            if toned is not None:
                o = toned
                changed += int(drawn_arms.sum())
                if report is not None:
                    report.add("skin_arms")
    if category == "upper_body":
        # bare legs drawn there (never a long top the parsing calls a skirt: that is the new garment)
        # (a top tried on never draws trousers or legs: those, or nothing at all, over the person's own
        # trousers are the model's leftovers, e.g. the product photo's white trousers)
        on_trousers = (paint & np.isin(orig_parse, (PANTS, *LEG_LABELS))
                       & np.isin(gen_parse, (0, PANTS, *LEG_LABELS)))
        # only where the person's own trousers really were (not the old long top's skirt part)
        on_trousers &= ~np.isin(orig_parse, (UPPER, DRESS))
        drawn_other = np.abs(np.asarray(Image.fromarray(o).resize((ww, hh), Image.BILINEAR), np.float32)
                             - np.asarray(work.convert("RGB").resize((ww, hh), Image.BILINEAR), np.float32)).sum(axis=2) > 40
        on_trousers &= drawn_other  # nothing to bring back where the drawing already is the trousers
        if on_trousers.sum() > 20:
            # with a soft edge at the full size, never the parse map's stair steps
            soft = cv2.GaussianBlur(cv2.resize(cv2.dilate(on_trousers.astype(np.uint8), np.ones((3, 3), np.uint8))
                                               .astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR),
                                    (0, 0), max(1.0, w / 400))[..., None]
            o = np.clip(o * (1 - soft) + src * soft, 0, 255).round().astype(np.uint8)
            changed += int(on_trousers.sum())
        own = np.isin(orig_parse, (PANTS,)) & ~paint
        drawn = paint & np.isin(gen_parse, (PANTS, *LEG_LABELS)) & np.isin(orig_parse, (UPPER, DRESS, SKIRT))
        if fix_on("trousers_below_top", off) and keypoints is not None and not long_garment:
            band = trouser_band(gen_parse, orig_parse, paint, keypoints)[0]
            # a pixel past the parsing's edge too: the drawing's own rim (a pale outline stayed, m10)
            drawn = drawn | (_grow(band, 2) & paint & ~np.isin(gen_parse, (*TOP_GARMENT, *ARM_LABELS)))
        uncovered = below_new_top(gen_parse, orig_parse, paint)
        if own.sum() <= 300 and uncovered.sum() > 50:
            # 6. a short top over a long one, and the person's own trousers aren't in the photo to
            #    copy (24 Nov 2026: a cropped tee on a woman in a long coat, photo ending at the hips:
            #    the model invented bare skin and a pink skirt, half see-through against the wall).
            #    Their own long top stays below the new one, like layering.
            soft = cv2.GaussianBlur(cv2.resize(cv2.dilate(uncovered.astype(np.uint8), np.ones((3, 3), np.uint8))
                                               .astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR),
                                    (0, 0), max(1.0, w / 400))[..., None]
            o = np.clip(o * (1 - soft) + src * soft, 0, 255).round().astype(np.uint8)
            changed += int(uncovered.sum())
            if report is not None:
                report.add("layered")
        elif own.sum() > 300 and drawn.sum() > 50:
            lab = cv2.cvtColor(o, cv2.COLOR_RGB2LAB).astype(np.float32)
            ref = cv2.cvtColor(src, cv2.COLOR_RGB2LAB).astype(np.float32)[up(own)]
            m = up(drawn)
            cur = lab[m]
            mu, sd = cur.mean(0), cur.std(0) + 1e-3
            rmu, rsd = ref.mean(0), ref.std(0) + 1e-3
            lab[m] = (cur - mu) * np.clip(rsd / sd, 0.5, 2.0) + rmu
            o = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)
            changed += int(drawn.sum())
    return Image.fromarray(np.ascontiguousarray(o)), changed


SKIN_LIMBS = (LEFT_ARM, RIGHT_ARM, LEFT_LEG, RIGHT_LEG)
LIMB_ROOM = 1 / 64  # drawn skin may reach this share of the height past the person's own limbs


def invented_limbs(gen_parse: np.ndarray, orig_parse: np.ndarray, paint: np.ndarray,
                   body: np.ndarray | None) -> np.ndarray:
    """Bare arms or legs the model drew where the person has none: outside DensePose's body (the
    person's real limbs, also under sleeves and loose clothes) and outside their own bare skin
    (24 Nov 2026: arms drawn longer and wider than the person's own). At the parse size; nothing
    without the body map. Laid in as the clean background, never as the model's limb."""
    if body is None or body.shape != gen_parse.shape:
        return np.zeros_like(paint)
    import cv2
    from scipy import ndimage

    skin = paint & np.isin(gen_parse, SKIN_LIMBS)
    real = body | np.isin(orig_parse, SKIN_LIMBS)
    fake = skin & ~_grow(real, max(4, round(gen_parse.shape[0] * LIMB_ROOM)))
    fake = cv2.morphologyEx(fake.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    lab, n = ndimage.label(fake)
    if n == 0:
        return fake
    sizes = np.bincount(lab.ravel())
    big = sizes >= 30
    big[0] = False
    return big[lab]


DRAWN_SHARE = 0.004  # of the picture: less than this drawn by the model is not worth a note


def accuracy_notes(orig_parse: np.ndarray, gen_parse: np.ndarray, paint: np.ndarray,
                   keypoints: np.ndarray | None, body: np.ndarray | None, category: str,
                   cover_legs: bool = False) -> list[str]:
    """What in the photo made the model guess, so the result is less exact (24 Nov 2026: the user
    wants the reasons with the result). Codes, worded for the user by services/tryon/main.py:

    arms_drawn / legs_drawn   bare arms or legs drawn where clothes covered them in the photo
    short_bottom              a full outfit's trousers drawn shorter: bare leg drawn under them
    loose_clothes             loose clothes hide the body (outline much wider than DensePose's body)
    hands_in_front            a wrist in front of the body: the garment behind the hand is guessed
    hair_over                 long hair over the garment: the garment under it is guessed
    object_over               a bag or object over the clothes
    cut_at_hips               the photo ends before the hips (a top's length is guessed)"""
    notes: list[str] = []
    n = gen_parse.size
    covered = np.isin(orig_parse, CLOTH_LABELS)
    if (paint & np.isin(gen_parse, ARM_LABELS) & covered).sum() > DRAWN_SHARE * n:
        notes.append("arms_drawn")
    legs_drawn = paint & np.isin(gen_parse, LEG_LABELS) & covered
    if legs_drawn.sum() > DRAWN_SHARE * n:
        notes.append("short_bottom" if cover_legs and category == "dresses" else "legs_drawn")
    elif cover_legs and category == "dresses" and (paint & np.isin(gen_parse, LEG_LABELS)).sum() > 2 * DRAWN_SHARE * n:
        notes.append("short_bottom")  # bare legs in the photo, and the model left them bare under the suit
    kp = np.asarray(keypoints, dtype=float) if keypoints is not None and len(keypoints) > L_HIP else None
    shoulders_ok = kp is not None and kp[R_SHOULDER].any() and kp[L_SHOULDER].any()
    hips = [kp[i][1] for i in (R_HIP, L_HIP) if kp[i].any()] if kp is not None else []
    if body is not None and body.shape == orig_parse.shape and shoulders_ok and hips:
        top, bottom = int(max(kp[R_SHOULDER][1], kp[L_SHOULDER][1]) + 0.04 * orig_parse.shape[0]), int(max(hips))
        o_l, o_r = _row_extents(np.isin(orig_parse, (*CLOTH_LABELS, *ARM_LABELS)))
        b_l, b_r = _row_extents(body)
        rows = [y for y in range(top, min(bottom, orig_parse.shape[0])) if o_l[y] >= 0 and b_l[y] >= 0]
        loose = [y for y in rows if (o_r[y] - o_l[y] + 1) > 1.2 * (b_r[y] - b_l[y] + 1)]
        if rows and len(loose) > 0.4 * len(rows):
            notes.append("loose_clothes")
    if shoulders_ok:
        x0, x1 = sorted((kp[R_SHOULDER][0], kp[L_SHOULDER][0]))
        sy = min(kp[R_SHOULDER][1], kp[L_SHOULDER][1])
        inset = 0.15 * (x1 - x0)
        for wrist in (R_WRIST, L_WRIST):
            wx, wy = kp[wrist]
            if kp[wrist].any() and x0 + inset < wx < x1 - inset and wy > sy:
                notes.append("hands_in_front")
                break
    garment_rows = paint.any(axis=1)
    if shoulders_ok:
        garment_rows[: int(min(kp[R_SHOULDER][1], kp[L_SHOULDER][1]))] = False
    below_shoulders = np.zeros_like(paint)
    below_shoulders[garment_rows] = True
    if (np.isin(orig_parse, (HAIR,)) & below_shoulders & _grow(paint, 2)).sum() > DRAWN_SHARE * n:
        notes.append("hair_over")
    if (np.isin(orig_parse, (BAG,)) & _grow(paint, 2)).sum() > DRAWN_SHARE * n / 2:
        notes.append("object_over")
    if category == "upper_body" and kp is not None and not hips:
        notes.append("cut_at_hips")
    return notes


def below_new_top(gen_parse: np.ndarray, orig_parse: np.ndarray, paint: np.ndarray) -> np.ndarray:
    """Below the new top's hem, where the person's own top or dress was and the model drew neither
    the new top nor arms or hands (bare skin, legs, a skirt, or nothing). The hem is the last row
    where the new top is at least a quarter of its widest row (a stray label lower down isn't it)."""
    top = np.isin(gen_parse, TOP_GARMENT)
    widths = top.sum(axis=1)
    if widths.max() == 0:
        return np.zeros_like(paint)
    hem = int(np.nonzero(widths >= 0.25 * widths.max())[0].max())
    below = np.zeros_like(paint)
    below[hem + 1:] = True
    return (paint & below & np.isin(orig_parse, (UPPER, DRESS))
            & ~np.isin(gen_parse, (*TOP_GARMENT, *ARM_LABELS, FACE, HAIR, NECK)))


TROUSER_ROOM = 1.06  # the drawn trousers may be this much wider than the person's own, measured below
TROUSER_REF_ROWS = 6  # rows of the person's own trousers needed below the painted area to measure them


def trouser_band(gen_parse: np.ndarray, orig_parse: np.ndarray, paint: np.ndarray,
                 keypoints: np.ndarray | None) -> tuple[np.ndarray, np.ndarray]:
    """A short top over a long kameez (1 Dec 2026, m10 and m05: the model filled the kameez's old place
    under a short polo with a pale skirt or a wide block). Below the new top's hem, where the old top was
    or where the model drew a skirt or trousers over the person's own trousers, their own trousers
    belong: as wide as their trousers are where the photo shows them (the rows below the painted area),
    centred from the hips down to them. Only for a top that is not worn long (the caller's job: a long
    kurti's lower half can be parsed as a skirt). Returns (inside, outside) at the parse size: what
    becomes their trousers, and what the model drew beside them (laid in as the clean background).
    Both empty when the trousers aren't in the photo below the painted area."""
    empty = np.zeros_like(paint)
    top = np.isin(gen_parse, TOP_GARMENT)
    widths = top.sum(axis=1)
    if widths.max() == 0:
        return empty, empty
    hem = int(np.nonzero(widths >= 0.25 * widths.max())[0].max())
    below = np.zeros_like(paint)
    below[hem + 1:] = True
    # where the old top was; or a skirt / trousers drawn over their own trousers or past the old
    # outline onto the background (a skirt wider than the kameez was)
    uncovered = below_new_top(gen_parse, orig_parse, paint) | (
        paint & below & np.isin(orig_parse, (0, PANTS)) & np.isin(gen_parse, (SKIRT, PANTS, *LEG_LABELS)))
    painted = np.flatnonzero(paint.any(axis=1))
    if uncovered.sum() <= 50 or not len(painted):
        return empty, empty
    own = (orig_parse == PANTS)
    own[: int(painted.max()) + 1] = False  # measured only where the photo is untouched
    if own.sum() <= 300:
        return empty, empty
    rows = np.flatnonzero(own.any(axis=1))
    l, r = _row_extents(own)
    ref = [y for y in rows[:24] if r[y] - l[y] > 4][:12]
    if len(ref) < TROUSER_REF_ROWS:  # too little of their trousers in the photo to measure (a window cut at the thighs)
        return empty, empty
    half = float(np.median([r[y] - l[y] + 1 for y in ref])) / 2 * TROUSER_ROOM
    low_cx = float(np.median([(l[y] + r[y]) / 2 for y in ref]))
    # the gap between the legs where the photo shows it (0 for a baggy shalwar): opened from the seat
    # down, so the trousers are two legs, not one column (m05)
    gaps = []
    for y in ref:
        inner = ~own[y, l[y]:r[y] + 1]
        gaps.append(int(inner.sum()) if inner.any() else 0)
    gap_half = float(np.median(gaps)) / 2 if gaps else 0.0
    kp = np.asarray(keypoints, dtype=float) if keypoints is not None and len(keypoints) > L_HIP else None
    hips = [kp[i] for i in (R_HIP, L_HIP) if kp is not None and kp[i].any()]
    top_cx = float(np.mean([h[0] for h in hips])) if hips else low_cx
    ys = np.flatnonzero(uncovered.any(axis=1))
    y0, y1 = int(ys.min()), max(int(ref[0]), int(ys.max()) + 1)
    shape = np.zeros_like(paint)
    w = paint.shape[1]
    seat = y0 + 0.35 * (y1 - y0)  # the legs part about a third of the way down to the knees
    for y in range(y0, min(y1, paint.shape[0])):
        t = (y - y0) / max(1, y1 - y0)
        cx = top_cx + (low_cx - top_cx) * t
        shape[y, max(0, round(cx - half)):min(w, round(cx + half) + 1)] = True
        if gap_half >= 1 and y > seat:
            g = gap_half * min(1.0, (y - seat) / max(1.0, y1 - seat))
            if g >= 0.5:
                shape[y, max(0, round(cx - g)):min(w, round(cx + g) + 1)] = False
    # beside the trousers, only what the model drew as a skirt or dress goes (m10's pale skirt); trousers or
    # legs it drew itself stay (1 Dec 2026: a black sweatshirt over a jacket, photo window cut at the thighs:
    # the model's own trousers were trimmed and the road showed through at the waist)
    return uncovered & shape, uncovered & ~shape & np.isin(gen_parse, (SKIRT, DRESS))


def garment_palette(garment: Image.Image, spread: int = 7) -> np.ndarray | None:
    """64x64 table over Lab (a//4, b//4): True for the colours the product photo has (widened by `spread`
    bins); None when the photo shows too little garment."""
    import cv2

    g = np.asarray(garment.convert("RGB").resize((192, 256), Image.BILINEAR))
    cloth = g.astype(np.float32).mean(axis=2) < 235
    if cloth.sum() < 300:
        return None
    lab_g = cv2.cvtColor(g, cv2.COLOR_RGB2LAB).astype(np.int32)[cloth]
    hist = np.zeros((64, 64), np.int32)
    np.add.at(hist, ((lab_g[:, 1] // 4).clip(0, 63), (lab_g[:, 2] // 4).clip(0, 63)), 1)
    have = hist > max(2, 0.001 * cloth.sum())
    return cv2.dilate(have.astype(np.uint8), np.ones((spread, spread), np.uint8)) > 0


def foreign_patches(out: Image.Image, garment: Image.Image, gen_parse: np.ndarray, paint: np.ndarray,
                    min_share: float = 0.0006) -> np.ndarray:
    """Patches of the drawn clothes (at the parse size) in a colour the product photo doesn't have
    anywhere (23 Nov 2026: an olive-green blob invented on a beige printed suit). Colour = the (a, b)
    of Lab, ignoring brightness (folds and shade), with some tolerance. Small specks are ignored."""
    import cv2
    from scipy import ndimage

    h, w = paint.shape
    have = garment_palette(garment, 7)  # +-12 units: a print drawn a little warmer is still its own colour
    if have is None:
        return np.zeros_like(paint)
    q = 4
    o = np.asarray(out.convert("RGB").resize((w, h), Image.BILINEAR))
    lab = cv2.cvtColor(o, cv2.COLOR_RGB2LAB).astype(np.int32)
    known = have[(lab[..., 1] // q).clip(0, 63), (lab[..., 2] // q).clip(0, 63)]
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    clothes = paint & np.isin(gen_parse, (UPPER, DRESS, SKIRT, PANTS, SCARF))
    foreign = clothes & ~known & (chroma > 12)  # a real colour, not a grey shadow
    foreign = ndimage.binary_opening(foreign, np.ones((3, 3), bool))
    lab_c, n = ndimage.label(foreign)
    if n == 0:
        return foreign
    sizes = np.bincount(lab_c.ravel())
    big = sizes >= min_share * h * w
    big[0] = False
    seeds = big[lab_c]
    if not seeds.any():
        return seeds
    # each patch grows into the touching pixels of its own colour that the product photo lacks too
    # (its paler or darker edge, which the tolerance above let through)
    out_m = np.zeros_like(seeds)
    ab = lab[..., 1:].astype(np.float32)
    for i in np.flatnonzero(big):
        patch = lab_c == i
        mean = ab[patch].mean(axis=0)
        alike = clothes & (np.linalg.norm(ab - mean, axis=2) < 16) & (chroma > 8)
        grown_lab, _ = ndimage.label(alike | patch)
        ids = np.unique(grown_lab[patch])
        out_m |= np.isin(grown_lab, ids[ids > 0])
    return out_m
