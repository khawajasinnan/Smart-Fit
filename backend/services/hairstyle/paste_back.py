"""Only the hair changes in a hairstyle preview (21 Nov 2026).

HairFastGAN works on an aligned 1024x1024 crop of the face (the FFHQ crop: a square turned and
scaled from the eyes and mouth) and returns the whole crop drawn again by a GAN, so the face, beard
and expression could drift (a slimmer face, other eyes) and the user only saw that crop at 768 px.

Here only the hair comes from HairFast: the hair before and after (its face parsing, label 13), a
little grown and softened, is warped back onto the user's own photo, at the photo's own resolution.
Everything else (face, beard, expression, ears the new hair leaves free, neck, clothes, background)
is the user's own pixels. The before/after pair is a 3:4 head-and-shoulders crop of the photo.

Pure numpy/OpenCV: unit-tested on the CPU, shipped to the Modal image (modal_app.py).
"""

from __future__ import annotations

import cv2
import numpy as np

ALIGNED = 1024  # HairFast's aligned crop
HAIR = 13  # hair in HairFast's face parsing (models/Alignment.py: mask == 13)
CLOTH = 18  # clothes in the same parsing (CelebAMask-HQ's 19 classes)


def ffhq_quad(lm: np.ndarray) -> np.ndarray:
    """The aligned crop's square in the photo's pixels, (4, 2): upper-left, lower-left, lower-right,
    upper-right. The same arithmetic as HairFast's align_face (utils/shape_predictor.py), from dlib's
    68 landmarks."""
    lm = np.asarray(lm, dtype=np.float64)
    eye_left, eye_right = lm[36:42].mean(axis=0), lm[42:48].mean(axis=0)
    eye_avg, eye_to_eye = (eye_left + eye_right) * 0.5, eye_right - eye_left
    mouth_avg = (lm[48] + lm[54]) * 0.5
    eye_to_mouth = mouth_avg - eye_avg
    x = eye_to_eye - np.flipud(eye_to_mouth) * [-1, 1]
    x /= np.hypot(*x)
    x *= max(np.hypot(*eye_to_eye) * 2.0, np.hypot(*eye_to_mouth) * 1.8)
    y = np.flipud(x) * [-1, 1]
    c = eye_avg + eye_to_mouth * 0.1
    return np.stack([c - x - y, c - x + y, c + x + y, c + x - y])


def aligned_to_photo(quad: np.ndarray, size: int = ALIGNED) -> np.ndarray:
    """2x3 matrix taking aligned-crop pixels to photo pixels (for cv2.warpAffine)."""
    ul, ll, ur = quad[0], quad[1], quad[3]
    a0, a1 = (ur - ul) / size, (ll - ul) / size
    t = ul + 0.5 * (a0 + a1)
    return np.array([[a0[0], a1[0], t[0]], [a0[1], a1[1], t[1]]], dtype=np.float64)


def scale_quad(quad: np.ndarray, s: float) -> np.ndarray:
    """The square made `s` times bigger about its centre (a wider look around the head)."""
    c = quad.mean(axis=0)
    return c + (quad - c) * s


def to_photo(aligned: np.ndarray, quad: np.ndarray, size: tuple[int, int], nearest: bool = False) -> np.ndarray:
    """An aligned-frame map (labels, mask or picture) in the photo's pixels; 0 outside the square."""
    m = aligned_to_photo(quad, aligned.shape[0])
    flags = cv2.INTER_NEAREST if nearest else cv2.INTER_LINEAR
    return cv2.warpAffine(aligned, m, size, flags=flags, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def join_far_hair(close: np.ndarray, far: np.ndarray) -> np.ndarray:
    """The close look's parsing with what a wider look adds where the close one saw nothing; of the wider
    look's hair, only the parts joined to the hair already found (25 Nov 2026: long hair on the shoulders
    was missed by the close look, and the wide look took a patch of a red sleeve for hair)."""
    merged = np.where(close == 0, far, close)
    hair = (merged == HAIR).astype(np.uint8)
    n, comp = cv2.connectedComponents(hair, connectivity=8)
    seed = close == HAIR
    keep = np.zeros(n, bool)
    keep[np.unique(comp[seed])] = True
    keep[0] = False
    stray = (merged == HAIR) & ~keep[comp]
    return np.where(stray, 0, merged).astype(close.dtype)


def head_hair(photo_labels: np.ndarray) -> np.ndarray:
    """The parsing's hair that belongs to the head: the biggest piece, and the pieces near it or the face
    or big in their own right (a long braid past the shoulders). 2 Dec 2026: on a photo among trees, bits
    of bark were parsed as hair; rebuilt as "background", they came out as a grey patch in the branches."""
    hair = (photo_labels == HAIR).astype(np.uint8)
    n, comp, stats, _ = cv2.connectedComponentsWithStats(hair, connectivity=8)
    if n <= 2:
        return hair > 0
    areas = stats[1:, cv2.CC_STAT_AREA]
    big = 1 + int(np.argmax(areas))
    k = max(3, round(max(photo_labels.shape[:2]) * 0.006))
    anchor = (comp == big) | ((photo_labels >= 1) & (photo_labels <= 12))
    near = cv2.dilate(anchor.astype(np.uint8), np.ones((6 * k + 1, 6 * k + 1), np.uint8)) > 0
    keep = np.zeros(n, bool)
    keep[np.unique(comp[near & (hair > 0)])] = True
    keep[1:] |= areas >= 0.15 * areas.max()
    keep[0] = False
    return keep[comp]


def main_piece(mask: np.ndarray, k: int) -> np.ndarray:
    """The mask's biggest piece and what touches it (within 6k) or is big in its own right; small loose bits
    far away are dropped (2 Dec 2026: a fleck of the drawing's grey background, parsed as hair, was laid
    in the trees above the head)."""
    n, comp, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 2:
        return mask
    areas = stats[1:, cv2.CC_STAT_AREA]
    big = 1 + int(np.argmax(areas))
    near = cv2.dilate((comp == big).astype(np.uint8), np.ones((6 * k + 1, 6 * k + 1), np.uint8)) > 0
    keep = np.zeros(n, bool)
    keep[np.unique(comp[near & mask])] = True
    keep[1:] |= areas >= 0.15 * areas.max()
    keep[0] = False
    return keep[comp]


def fill_holes(mask: np.ndarray, max_frac: float = 0.01) -> np.ndarray:
    """The mask with its small enclosed holes filled (under `max_frac` of the mask; a real gap, e.g. between
    long hair and the neck, is bigger and stays). 2 Dec 2026: a shiny
    patch of the drawn hair was parsed as "not hair", and the leaves behind showed through it."""
    inv = (~mask).astype(np.uint8)
    n, comp, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    h, w = mask.shape[:2]
    out = mask.copy()
    limit = max_frac * int(mask.sum())
    for i in range(1, n):
        x, y, bw, bh, area = stats[i, :5]
        if x > 0 and y > 0 and x + bw < w and y + bh < h and area <= limit:
            out[comp == i] = True
    return out


def face_parts(photo_labels: np.ndarray, parts: tuple = (2, 3, 4, 5, 6, 7, 10, 11, 12)) -> np.ndarray:
    """The eyes, brows, nose, mouth (and glasses) that are on the face: pieces outside the face skin's box
    are dropped. 2 Dec 2026: a curl on the crown parsed as a "brow" stretched the face's outline up to the
    top of the head, and the user's old hair was cloned back over the new style."""
    mask = np.isin(photo_labels, parts).astype(np.uint8)
    skin = (photo_labels == 1).astype(np.uint8)
    n, comp, stats, _ = cv2.connectedComponentsWithStats(skin, connectivity=8)
    if n <= 1 or not mask.any():
        return mask > 0
    s = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h = (int(v) for v in stats[s, :4])
    m = round(0.06 * max(w, h))
    box = np.zeros_like(mask)
    box[max(0, y - m):y + h + m, max(0, x - m):x + w + m] = 1
    pn, pcomp, _, cents = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros(pn, bool)
    for i in range(1, pn):
        cx, cy = int(round(cents[i][0])), int(round(cents[i][1]))
        keep[i] = bool(box[min(max(cy, 0), box.shape[0] - 1), min(max(cx, 0), box.shape[1] - 1)])
    return keep[pcomp]


def own_colour(new: np.ndarray, new_hair: np.ndarray, photo: np.ndarray, own_hair: np.ndarray) -> np.ndarray:
    """The drawn hair in the user's own hair colour (LAB medians: the hue and the brightness of their hair,
    the drawing's own light and strands kept). 2 Dec 2026: a black-haired man came out brown, the colour of
    the gallery's reference cut-out. The user's colour is read from the core of their hair (the edges of
    curly hair let sky and leaves through). Nothing changes when the photo shows too little of their hair."""
    k = max(3, round(max(photo.shape[:2]) * 0.004))
    core = cv2.erode(own_hair.astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    if core.sum() < 400:
        core = own_hair
    if core.sum() < 400 or new_hair.sum() < 400:
        return new
    lab_n = cv2.cvtColor(new, cv2.COLOR_RGB2LAB).astype(np.float32)
    ref = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)[core]
    ref = ref[ref[:, 0] <= np.percentile(ref[:, 0], 85)]  # sunlit sky or skin between the strands left out
    src = lab_n[new_hair]
    med_s, med_r = np.median(src, axis=0), np.median(ref, axis=0)
    mad_s = np.median(np.abs(src - med_s), axis=0) + 0.5
    mad_r = np.median(np.abs(ref - med_r), axis=0) + 0.5
    out = lab_n.copy()
    # brightness: towards theirs, the drawing's shading kept
    out[..., 0] += np.clip(med_r[0] - med_s[0], -40.0, 25.0)
    # hue: their hair's, with no more colour spread than theirs (a drawn brown shine stays no brown streak)
    scale = np.clip(mad_r[1:] / mad_s[1:], 0.3, 1.2)
    out[..., 1:] = (lab_n[..., 1:] - med_s[1:]) * scale + med_r[1:]
    m = cv2.GaussianBlur(new_hair.astype(np.float32), (0, 0), float(k))[..., None]
    mixed = np.clip(lab_n * (1 - m) + out * m, 0, 255).astype(np.uint8)
    return cv2.cvtColor(mixed, cv2.COLOR_LAB2RGB)


def old_hair(photo_labels: np.ndarray, photo: np.ndarray | None = None) -> np.ndarray:
    """The photo's own hair (from the wide parsing, in its pixels), a little grown, but never into the
    face, ears, neck or clothes: what a new style may leave bare and must be rebuilt as background.
    With `photo`: also the hair's tips lying over the clothes, which the parsing calls clothes (pixels
    just below the hair with the hair's own colour; 25 Nov 2026, strands stayed on a shoulder)."""
    h, w = photo_labels.shape[:2]
    k = max(3, round(max(h, w) * 0.006))
    hair = head_hair(photo_labels)
    old = cv2.dilate(hair.astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    old &= ~((photo_labels != 0) & (photo_labels != HAIR))
    if photo is not None and hair.sum() > 200:
        lab = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)
        ref = np.median(lab[hair], axis=0)
        spread = np.maximum(lab[hair].std(axis=0), 6.0)
        close = (np.abs(lab - ref) / spread).max(axis=-1) < 1.6  # the hair's colour
        reach = cv2.dilate(hair.astype(np.uint8), np.ones((6 * k + 1, 6 * k + 1), np.uint8)) > 0
        tips = (photo_labels == CLOTH) & close & reach
        if tips.any():
            tips = cv2.dilate(tips.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
            old |= tips & (photo_labels == CLOTH)
    return old


def hair_over_clothes(photo_labels: np.ndarray) -> bool:
    """The user's own hair lies over their clothes (long hair on the shoulders or chest): its thinnest tips
    there can't always be told from the fabric, so a few may stay faintly under a new style."""
    hair = photo_labels == HAIR
    if hair.sum() < 200:
        return False
    k = max(3, round(max(photo_labels.shape) * 0.006))
    touch = cv2.dilate(hair.astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    contact = touch & (photo_labels == CLOTH)
    if int(contact.sum()) <= 0.04 * int(hair.sum()):  # a short cut meeting a collar touches less
        return False
    face_rows = np.nonzero(((photo_labels >= 1) & (photo_labels <= 12)).any(axis=1))[0]
    if len(face_rows) == 0:
        return True
    # and it reaches clearly below the chin (onto the shoulders or chest), not just the nape at a collar
    return int(np.nonzero(contact.any(axis=1))[0].max()) > face_rows.max() + 0.03 * photo_labels.shape[0]


def rebuild_background(photo: np.ndarray, photo_labels: np.ndarray, inpaint=None, max_side: int = 1024) -> np.ndarray:
    """The photo with its old hair turned into the background behind it (25 Nov 2026). Shown a head,
    LaMa draws hair back where the hair was (a dark, blurry ghost round the new style: part of the "wig"
    look); so the whole person is hidden from it, it fills the area with the background alone, and only
    the old hair's part of that is used."""
    old = old_hair(photo_labels, photo)
    if not old.any():
        return photo
    h, w = photo_labels.shape[:2]
    k = max(3, round(max(h, w) * 0.012))
    # the head and neck are hidden; clothes are not (hiding the whole body left LaMa so big an area that
    # it drew coloured smears into a plain studio wall, 25 Nov 2026)
    head = ((photo_labels >= 1) & (photo_labels <= 12)) | (photo_labels == HAIR)  # face and hair; the neck stays
    person = cv2.dilate(head.astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    behind = rebuild(photo, person | old, inpaint=inpaint, max_side=max_side)
    # next to the face (old hair over the forehead and temples) the background is the wrong fill: there the
    # person's own surroundings are rebuilt as before (a pale line across a forehead, 25 Nov 2026)
    # only the face itself (skin, eyes, brows, nose, mouth, ears: labels 1-12), not the neck or clothes:
    # the old way redraws hair, so it is kept to where hair lay over the face (25 Nov 2026: strands of the
    # old hair came back at the neck)
    face = (photo_labels == 1) | face_parts(photo_labels, tuple(range(2, 13)))
    # inside the face's outline (its convex hull: a fringe over the forehead lies inside it even far from
    # any skin the parsing saw), a little grown
    near = face.astype(np.uint8)
    pts = cv2.findNonZero(near)
    if pts is not None and len(pts) >= 3:
        cv2.fillConvexPoly(near, cv2.convexHull(pts), 1)
    near = cv2.dilate(near, np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
    if (old & near).any():
        local = rebuild(photo, old, inpaint=inpaint, max_side=max_side)
        # a soft switch between the two fills (a hard one showed as a step at the top of a head)
        wgt = cv2.GaussianBlur(near.astype(np.float32), (0, 0), float(k))[..., None]
        behind = (local.astype(np.float32) * wgt + behind.astype(np.float32) * (1 - wgt)).round().astype(np.uint8)
    return np.where(old[..., None], behind, photo)


def rebuild(photo: np.ndarray, mask: np.ndarray, inpaint=None, max_side: int = 1024) -> np.ndarray:
    """The photo with `mask` rebuilt from what is around it, on a crop around the mask at up to
    `max_side` px (multiples of 8). `inpaint(rgb, mask) -> rgb`: LaMa on the GPU (modal_app.py);
    OpenCV Telea otherwise. 22 Nov 2026: Telea left a smooth, blurry patch of wall round the new
    hair (it can only smear the colours at the edge inwards); LaMa draws the wall's own texture."""
    if not mask.any():
        return photo
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    pad = max(16, round(0.25 * max(ys.max() - ys.min() + 1, xs.max() - xs.min() + 1)))
    x0, x1 = max(0, xs.min() - pad), min(w, xs.max() + 1 + pad)
    y0, y1 = max(0, ys.min() - pad), min(h, ys.max() + 1 + pad)
    crop, mc = photo[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    ch, cw = mc.shape
    f = min(1.0, max_side / max(ch, cw))
    sw, sh = max(8, round(cw * f / 8) * 8), max(8, round(ch * f / 8) * 8)
    small = cv2.resize(crop, (sw, sh), interpolation=cv2.INTER_AREA)
    ms = cv2.resize(mc.astype(np.uint8), (sw, sh), interpolation=cv2.INTER_LINEAR) > 0
    if inpaint is None:
        filled = cv2.inpaint(np.ascontiguousarray(small), ms.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
    else:
        filled = np.asarray(inpaint(small, ms), dtype=np.uint8)
    up = cv2.resize(filled, (cw, ch), interpolation=cv2.INTER_CUBIC)
    out = photo.copy()
    out[y0:y1, x0:x1] = np.where(mc[..., None], up, crop)
    return out


SKIN = 1  # face skin in the same parsing
BORDER = 0.04  # share of the aligned square at its edge where the new hair fades out


def guided_filter(guide: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """He et al.'s guided filter (grey guide 0..1, p 0..1): `p` with edges that follow the guide's own,
    so a hair mask's edge follows the strands in the picture instead of a blurred outline."""
    def box(x):
        return cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))

    mean_i, mean_p = box(guide), box(p)
    var_i = box(guide * guide) - mean_i * mean_i
    cov_ip = box(guide * p) - mean_i * mean_p
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i
    return np.clip(box(a) * guide + box(b), 0, 1)


def match_skin(aligned: np.ndarray, original: np.ndarray, gen_labels: np.ndarray, orig_labels: np.ndarray) -> np.ndarray:
    """The model's picture with its skin tone brought to the photo's own (Lab mean and spread, measured
    where both are skin): its new forehead and temples (where old hair was) then meet the user's own
    skin without a tone line, a part of the "wig" look (24 Nov 2026). Hair is left as drawn."""
    both = (gen_labels == SKIN) & (orig_labels == SKIN)
    if both.sum() < 500:
        return aligned
    g = cv2.cvtColor(aligned, cv2.COLOR_RGB2LAB).astype(np.float32)
    o = cv2.cvtColor(original, cv2.COLOR_RGB2LAB).astype(np.float32)
    out = g.copy()
    skin = gen_labels == SKIN
    for c in range(3):
        gm, gs = g[..., c][both].mean(), g[..., c][both].std() + 1e-3
        om, os_ = o[..., c][both].mean(), o[..., c][both].std() + 1e-3
        out[..., c] = np.where(skin, (g[..., c] - gm) * np.clip(os_ / gs, 0.8, 1.25) + om, g[..., c])
    return cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB)


def _blur_inside(x: np.ndarray, mask: np.ndarray, sigma: float) -> np.ndarray:
    """`x` averaged over the nearby pixels of `mask` only (normalised convolution): the light of the
    user's own hair, carried a little past its edge."""
    m = mask.astype(np.float32)
    num = cv2.GaussianBlur(x * m, (0, 0), sigma)
    den = cv2.GaussianBlur(m, (0, 0), sigma)
    return num / np.maximum(den, 1e-4), den


def _fine(lum: np.ndarray) -> np.ndarray:
    """The fine detail (grain, strands) of a luminance picture."""
    return lum - cv2.GaussianBlur(lum, (0, 0), 1.2)


LIGHT_RANGE = (0.75, 1.45)  # how much darker / brighter the scene's light may make a part of the new hair
CONTRAST_RANGE = (0.9, 1.6)  # how much the new hair's light-to-dark range may grow or shrink
GRAIN = 0.85  # share of the missing grain put back


def finish_hair(new: np.ndarray, photo: np.ndarray, alpha: np.ndarray, own_hair: np.ndarray) -> np.ndarray:
    """The drawn hair (`new`, photo frame, where `alpha` > 0) made to belong to the photo (25 Nov 2026,
    the user: "a wig-like look"). The model draws hair evenly lit, smooth and flat; the photo's own hair
    (`own_hair`, bool) has the scene's light (a sunny side, a shaded side), a range from highlight to
    shadow, and the camera's grain. So, on the new hair only:
    1. the light: brighter where the user's own hair was lit, darker where it was in shade;
    2. the range: highlights and shadows spread like the user's own hair's (within limits);
    3. the grain: the photo's fine noise added where the drawing is smoother than the photo.
    Without enough of the user's own hair to read (bald, covered, cropped) it is returned unchanged."""
    if own_hair.sum() < 400 or (alpha > 0.5).sum() < 400:
        return new
    lab = cv2.cvtColor(np.clip(new, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    ref = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)
    L, R = lab[..., 0], ref[..., 0]
    hair = alpha > 0.5
    size = float(np.sqrt(max(own_hair.sum(), hair.sum())))  # about the head's size in pixels
    # 1. the scene's light on the head, read from the user's own hair, spread smoothly over the new hair
    light, reach = _blur_inside(R, own_hair, sigma=max(4.0, size * 0.18))
    mean_own = float(R[own_hair].mean())
    ratio = np.clip(light / max(mean_own, 1.0), *LIGHT_RANGE)
    ratio = np.where(reach > 0.02, ratio, 1.0)  # far from any own hair: no light to read
    L = L * ratio
    # 2. the range: the new hair's spread matched to the user's own hair's, about the same mean
    sn, so = float(L[hair].std()) + 1e-3, float(R[own_hair].std()) + 1e-3
    mn = float(L[hair].mean())
    L = mn + (L - mn) * float(np.clip(so / sn, *CONTRAST_RANGE))
    # 3. the grain the drawing lacks
    gn, go = float(_fine(L)[hair].std()), float(_fine(R)[own_hair].std())
    if go > gn:
        rng = np.random.default_rng(7)
        noise = cv2.GaussianBlur(rng.standard_normal(L.shape).astype(np.float32), (0, 0), 0.6)
        noise /= float(noise.std()) + 1e-6
        L = L + noise * np.sqrt(go * go - gn * gn) * GRAIN
    lab[..., 0] = np.clip(L, 0, 255)
    out = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
    w = np.clip(alpha, 0, 1)[..., None]
    return out * w + np.asarray(new, np.float32) * (1 - w)


def trim_rim(alpha: np.ndarray) -> np.ndarray:
    """The new hair's outline pulled in by a hair's breadth (about 1% of its size): the model draws a thin
    light line along the outside of the hair, where its own background meets it, which showed as a pale
    rim round the head (25 Nov 2026)."""
    area = float((alpha > 0.5).sum())
    if area < 400:
        return alpha
    k = max(1, round(np.sqrt(area) * 0.01))
    eroded = cv2.erode(alpha.astype(np.float32), np.ones((2 * k + 1, 2 * k + 1), np.uint8))
    return np.minimum(alpha, cv2.GaussianBlur(eroded, (0, 0), max(0.8, k / 2)))


def clean_edge(new: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """At the soft edge of the new hair, the hair's own colour carried outwards instead of the model's
    background behind it (25 Nov 2026: a thin bright rim round the hair against a darker scene)."""
    core = (alpha > 0.9).astype(np.float32)
    if core.sum() < 100:
        return new
    edge = (alpha > 0.02) & (alpha <= 0.9)
    sigma = max(1.5, float(np.sqrt(core.sum())) * 0.01)
    num = cv2.GaussianBlur(np.asarray(new, np.float32) * core[..., None], (0, 0), sigma)
    den = cv2.GaussianBlur(core, (0, 0), sigma)[..., None]
    carried = num / np.maximum(den, 1e-4)
    ok = edge[..., None] & (den > 0.02)
    return np.where(ok, carried, new)


def compose(photo: np.ndarray, aligned: np.ndarray, quad: np.ndarray, gen_labels: np.ndarray,
            old_hair_aligned: np.ndarray, photo_labels: np.ndarray, plate: np.ndarray | None = None,
            original_aligned: np.ndarray | None = None, orig_labels: np.ndarray | None = None,
            finish: bool = True, keep_own_below: bool = False, fill: np.ndarray | None = None,
            fill_labels: np.ndarray | None = None) -> np.ndarray:
    """The preview on the user's own photo (RGB uint8, any size).

    * The model's picture only for the new hair, and for what was hair but the model made face, ear or
      neck (a forehead under bangs that went): `gen_labels`/`old_hair_aligned` in the aligned frame.
    * The old hair the new picture does not cover becomes the photo's own background, rebuilt from the
      wall around it (OpenCV Telea), never the model's background (a pale halo round the new hair,
      21 Nov 2026). `photo_labels`: the face parsing of a wider look at the photo, in its pixels
      (it also finds the hair above the model's square: a tuft of the old hair stayed).
    * Everything else is the photo's own pixels.
    `plate`: the photo with its old hair already rebuilt (`rebuild(photo, old_hair(photo_labels))`,
    the same for every style, so made once); None: rebuilt here with Telea.

    24 Nov 2026 (the "pasted wig" look): the edge follows the drawn strands (guided filter), the new
    hair fades out at the aligned square's edge, and where it runs off the square the user's own hair
    beyond it stays (a straight cut-off line showed); with `original_aligned`/`orig_labels` (the user's
    aligned face and its parsing) the model's skin is matched to the user's. `finish` (25 Nov 2026): the
    new hair gets the photo's light, range and grain (finish_hair). `keep_own_below` (the 24 Nov
    behaviour, now off): a long style's continuation below the square is the user's own hair.
    `fill` / `fill_labels` (2 Dec 2026): a drawing of the whole picture (Qwen-Image-Edit) lined up with the
    photo, and its parsing: then compose_drawn makes the preview (the drawn head, the real inner face)."""
    h, w = photo.shape[:2]
    if fill is not None and fill_labels is not None and fill.shape[:2] == (h, w):
        return compose_drawn(photo, fill, fill_labels, photo_labels, plate)
    n = gen_labels.shape[0]
    if original_aligned is not None and orig_labels is not None and orig_labels.shape == gen_labels.shape:
        aligned = match_skin(aligned, original_aligned, gen_labels, orig_labels)
    gan = (gen_labels == HAIR) | (old_hair_aligned & (gen_labels != 0))
    gan = cv2.dilate(gan.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
    grey = cv2.cvtColor(cv2.resize(aligned, (n, n), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY)
    soft = guided_filter(grey.astype(np.float32) / 255, cv2.GaussianBlur(gan, (0, 0), 1.5), max(2, n // 256), 1e-3)
    # fade out over the square's side and bottom edge band (a hard edge there showed as a straight
    # cut-off line); never at the top, where the old hair above is cleared anyway
    band = max(2, round(BORDER * n))
    idx = np.arange(n, dtype=np.float32)
    sides = np.clip(np.minimum(idx, idx[::-1]) / band, 0, 1)
    bottom = np.clip(idx[::-1] / band, 0, 1)
    # a long style going on past the square's bottom: the user's own hair is NOT kept as its
    # continuation any more (25 Nov 2026, the user: the original hair must never show with a new style;
    # it also left a see-through band where the two met); the new hair tapers out over a longer band
    long_style = ((gen_labels == HAIR) & (bottom[:, None] < 1))[n // 2:].sum() > 0.002 * n * n
    if long_style and not keep_own_below:
        bottom = np.clip(idx[::-1] / (3 * band), 0, 1) ** 1.5
    fade = np.minimum(sides[None, :], bottom[:, None])
    a = to_photo(soft * fade, quad, (w, h))[..., None]
    if finish:
        a = trim_rim(a[..., 0])[..., None]
    old = old_hair(photo_labels, photo)
    clear = old.astype(np.float32)
    runs_off = (gen_labels == HAIR) & (fade < 1)
    runs_off[: n // 2] = False
    if keep_own_below and runs_off.sum() > 0.002 * runs_off.size:
        # a long style going on past the square: the user's own hair below and beside it stays as the
        # continuation the model couldn't draw. Cleared: inside the square (fading out over its edge
        # band) and everything above its middle; kept: outside it, lower down. A wide frame of 3x the
        # square holds that map, so the switch is soft (a square outline showed, 24 Nov 2026).
        big = np.zeros((3 * n, 3 * n), np.float32)
        big[: 3 * n // 2] = 1  # above the square's middle row: cleared
        big[n:2 * n, n:2 * n] = np.maximum(fade, big[n:2 * n, n:2 * n] * (np.arange(n)[:, None] < n // 2))
        big = cv2.GaussianBlur(big, (0, 0), band / 2)
        clear *= to_photo(big, scale_quad(quad, 3.0), (w, h))
    base = photo.astype(np.float32)
    if old.any():
        if plate is None:
            plate = rebuild_background(photo, photo_labels)
        p = cv2.GaussianBlur(clear, (0, 0), 1.5)[..., None]
        base = base * (1 - p) + plate.astype(np.float32) * p
    new = cv2.warpAffine(aligned, aligned_to_photo(quad, aligned.shape[0]), (w, h), flags=cv2.INTER_LANCZOS4,
                         borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
    if finish:  # the scene's light, range and grain on the new hair (finish_hair)
        hair_now = to_photo((gen_labels == HAIR).astype(np.float32), quad, (w, h)) * a[..., 0]
        new = finish_hair(new, photo, hair_now, old)
        new = clean_edge(new, a[..., 0])
    return np.clip(base * (1 - a) + new * a, 0, 255).round().astype(np.uint8)


INNER_FACE = (2, 3, 4, 5, 6, 7, 10, 11, 12)  # nose, glasses, eyes, brows, mouth, lips
DRAWN_HEAD = (1, *INNER_FACE, 8, 9, 15, HAIR, 16, 17)  # face, ears, earrings, hair, neck


def compose_drawn(photo: np.ndarray, fill: np.ndarray, fill_labels: np.ndarray, photo_labels: np.ndarray,
                  plate: np.ndarray | None = None) -> np.ndarray:
    """The preview from a drawing of the WHOLE picture (Qwen-Image-Edit, 2 Dec 2026), already lined up
    with the photo by the faces (`fill`, its parsing `fill_labels`, in the photo's pixels):
    * the drawing's head (hair, face outline, ears, neck), drawn as one piece, and its clothes where the
      user's old hair lay over theirs: where long hair goes, the shoulders under it are drawn, not a
      rebuilt "wall" (a blurry band on a tight photo);
    * the user's REAL eyes, brows, nose and mouth on it, blended into the drawn skin (seamlessClone): the
      identity stays the photo's;
    * everything else (background, clothes) the photo's own, the old hair rebuilt as background (`plate`).
    Laying only the drawing's hair on the real face left seams: the drawn face is a little wider or
    shifted, so its hairline or cheek showed as a see-through strand across a woman's cheek."""
    h, w = photo.shape[:2]
    k = max(3, round(max(h, w) * 0.006))
    old = old_hair(photo_labels, photo)
    head = np.isin(fill_labels, DRAWN_HEAD) | (old & (fill_labels == CLOTH))
    head = cv2.morphologyEx(head.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8)) > 0
    head = main_piece(head, k)  # a bit of the drawing's grey background parsed as hair stays out
    head = fill_holes(head)  # a shine on the new hair parsed as "not hair" showed the wall through it
    if plate is None and old.any():
        plate = rebuild_background(photo, photo_labels)
    base = np.where(old[..., None], plate, photo) if plate is not None else photo
    m = cv2.GaussianBlur(head.astype(np.float32), (0, 0), k / 2)[..., None]
    # the drawn hair in the user's own colour (the gallery's cut-out has its own), and the drawn skin (a forehead
    # where old bangs were) in the user's own skin tone, so it meets the real face without a join
    fill = own_colour(fill, head & (fill_labels == HAIR), photo, head_hair(photo_labels))
    fill = own_skin(fill, head & (fill_labels == 1), photo, (photo_labels == 1) & ~old)
    comp = np.clip(base.astype(np.float32) * (1 - m) + fill.astype(np.float32) * m, 0, 255).astype(np.uint8)
    # 3 Dec 2026: the real face is laid back with a soft edge, no longer by seamlessClone: its edge ran through
    # the dark new hair and the colour bled in (dark smears down the cheeks, see-through bangs), and it
    # copied the bottom of old bangs back over a new, open forehead
    return keep_real_face(comp, photo, photo_labels, fill_labels, old, k)


def own_skin(new: np.ndarray, new_skin: np.ndarray, photo: np.ndarray, own: np.ndarray) -> np.ndarray:
    """The drawn skin moved to the user's own skin tone (LAB medians; the drawing's shading kept)."""
    if own.sum() < 400 or new_skin.sum() < 400:
        return new
    lab_n = cv2.cvtColor(new, cv2.COLOR_RGB2LAB).astype(np.float32)
    ref = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB).astype(np.float32)[own]
    shift = np.median(ref, axis=0) - np.median(lab_n[new_skin], axis=0)
    k = max(3, round(max(new.shape[:2]) * 0.004))
    m = cv2.GaussianBlur(new_skin.astype(np.float32), (0, 0), float(k))[..., None]
    out = np.clip(lab_n + shift * m, 0, 255).astype(np.uint8)
    return cv2.cvtColor(out, cv2.COLOR_LAB2RGB)


def stray_strands(photo: np.ndarray, photo_labels: np.ndarray, old: np.ndarray, k: int) -> np.ndarray:
    """Thin strands of the user's old hair lying over the face, which the parsing calls skin (3 Dec 2026: they
    stayed as dark streaks down a woman's cheeks under a new style): skin pixels much darker than the face's
    own skin, within reach of the old hair."""
    skin = photo_labels == 1
    if skin.sum() < 400 or not old.any():
        return np.zeros_like(skin)
    lum = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32)
    ref = float(np.median(lum[skin]))
    near = cv2.dilate(old.astype(np.uint8), np.ones((6 * k + 1, 6 * k + 1), np.uint8)) > 0
    dark = skin & near & (lum < ref - 28)
    return cv2.dilate(dark.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def keep_real_face(out: np.ndarray, photo: np.ndarray, photo_labels: np.ndarray, fill_labels: np.ndarray,
                   old: np.ndarray, k: int) -> np.ndarray:
    """The user's whole real face (its skin, cheeks, jaw and beard: the face's shape) wherever the new hair
    doesn't cover it and their old hair didn't lie. 2 Dec 2026, the user: "the model is changing the face
    structure": the drawing (Qwen) slimmed the cheeks and jaw, and only the eyes, nose and mouth were real."""
    face = ((photo_labels == 1) | face_parts(photo_labels, (2, 3, 4, 5, 6, 7, 10, 11, 12))) & ~old
    # the forehead above the brows stays the drawing's: a curl of the old hair lying on the forehead is
    # parsed as skin, and it came back over the new style
    brow_rows = np.nonzero(face_parts(photo_labels, (6, 7)).any(axis=1))[0]
    if len(brow_rows):
        face[:max(0, int(brow_rows.min()) - k)] = False
    new_hair = cv2.dilate((fill_labels == HAIR).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    # new hair may lie over the face only down to the eyes (bangs, a fringe, a side-swept lock); below them the
    # real cheeks and jaw always win (3 Dec 2026: the drawing's face was a little narrower, and its hair showed
    # as dark streaks down the real cheeks)
    eye_rows = np.nonzero(face_parts(photo_labels, (4, 5)).any(axis=1))[0]
    if len(eye_rows):
        new_hair[int(eye_rows.max()) + k:] = False
    real = cv2.erode((face & ~new_hair).astype(np.uint8), np.ones((k, k), np.uint8))
    if real.sum() < 400:
        return out
    # a soft join where the real face meets the drawing's skin (a cheek drawn where old hair lay: a hard join
    # showed as a curved line), a crisp one against the new hair (no see-through hair)
    narrow = cv2.GaussianBlur(real.astype(np.float32), (0, 0), k / 2)
    wide = cv2.GaussianBlur(real.astype(np.float32), (0, 0), 2.5 * k)
    drawn_skin = cv2.dilate((fill_labels == 1).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    # only below the eyes (the cheeks and jaw): higher up, a softer join blended the real eye with the drawing's
    # under a side fringe (a faint double eye)
    below = np.ones(real.shape, np.float32)  # 0 above the eyes, fading in to 1 a little below them
    if len(eye_rows):
        rows = np.arange(real.shape[0], dtype=np.float32)[:, None]
        start = float(eye_rows.max())
        below = np.broadcast_to(np.clip((rows - start) / (6.0 * k), 0.0, 1.0), real.shape).astype(np.float32)
    sel = (drawn_skin & (real == 0)).astype(np.float32) * below
    s = (narrow * (1 - sel) + wide * sel)[..., None]
    clean = without_fine_strands(photo, photo_labels, old, k)
    eyes = cv2.dilate(face_parts(photo_labels, (4, 5, 6, 7)).astype(np.uint8), np.ones((4 * k + 1, 4 * k + 1), np.uint8)) > 0
    out = continue_shading(out, clean, (real > 0) & ~eyes, drawn_skin & (below > 0), k, plain=eyes, ramp=below)
    return np.clip(out.astype(np.float32) * (1 - s) + clean.astype(np.float32) * s, 0, 255).astype(np.uint8)


def continue_shading(out: np.ndarray, photo: np.ndarray, real: np.ndarray, drawn_skin: np.ndarray,
                     k: int, plain: np.ndarray | None = None, ramp: np.ndarray | None = None) -> np.ndarray:
    """The drawn skin next to the real face (a cheek drawn where the old hair lay) in the colour of the nearest
    real skin, with the drawing's own fine texture, fading into the drawing further out (3 Dec 2026: the
    photo's cheek darkened towards the old hair, the drawn strip was evenly lit, and the join read as a line)."""
    if real.sum() < 400:
        return out
    dist, lab = cv2.distanceTransformWithLabels((~real).astype(np.uint8), cv2.DIST_L2, 5,
                                                labelType=cv2.DIST_LABEL_PIXEL)
    reach = 8.0 * k
    strip = drawn_skin & ~real & (dist < reach)
    if strip.sum() < 50:
        return out
    zero = np.flatnonzero(real.ravel())  # the real pixels, in the order distanceTransform labels them
    idx = np.clip(lab.ravel() - 1, 0, len(zero) - 1)
    nearest = photo.reshape(-1, 3)[zero[idx]].reshape(photo.shape).astype(np.float32)
    nearest = cv2.GaussianBlur(nearest, (0, 0), float(k))
    o = out.astype(np.float32)
    detail = o - cv2.GaussianBlur(o, (0, 0), float(k))
    if plain is not None:  # by the eyes: plain skin, none of the drawing's own (misplaced) eye make-up
        detail *= (1.0 - cv2.GaussianBlur(plain.astype(np.float32), (0, 0), float(k)))[..., None]
    shaded = nearest + detail
    w = np.clip(1.0 - dist / reach, 0.0, 1.0) * strip
    if ramp is not None:
        w = w * ramp
    w = cv2.GaussianBlur(w.astype(np.float32), (0, 0), k / 2)[..., None]
    return np.clip(o * (1 - w) + shaded * w, 0, 255).astype(np.uint8)


def without_fine_strands(photo: np.ndarray, photo_labels: np.ndarray, old: np.ndarray, k: int) -> np.ndarray:
    """The photo with the old hair's finest strands over the face's edges painted over with the skin around
    them (3 Dec 2026: thin, half see-through strands stayed as streaks down a woman's cheeks). Thin dark lines
    are found by a black-hat filter (the "dull razor" method) in a band of skin next to the old hair. Not done
    on a bearded face (a dark chin): its beard and sideburns would be taken for strands."""
    skin = photo_labels == 1
    if skin.sum() < 400 or not old.any():
        return photo
    lum = cv2.cvtColor(photo, cv2.COLOR_RGB2LAB)[..., 0]
    ref = float(np.median(lum[skin]))
    rows = np.nonzero(skin.any(axis=1))[0]
    chin = skin.copy()
    chin[: rows.min() + int(0.75 * (rows.max() - rows.min()))] = False  # the bottom quarter of the face
    if chin.sum() > 100 and float(np.median(lum[chin])) < ref - 25:
        return photo  # a beard
    near = cv2.dilate(old.astype(np.uint8), np.ones((12 * k + 1, 12 * k + 1), np.uint8)) > 0
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
    hat = cv2.morphologyEx(lum, cv2.MORPH_BLACKHAT, kernel)
    strands = skin & near & (hat > 10)
    # never the eyes, brows, nose or mouth (eyeliner and lip lines are parsed as skin, and were smudged)
    features = face_parts(photo_labels, (2, 4, 5, 6, 7, 10, 11, 12)).astype(np.uint8)
    strands &= cv2.dilate(features, np.ones((6 * k + 1, 6 * k + 1), np.uint8)) == 0
    if strands.sum() < 20:
        return photo
    strands = cv2.dilate(strands.astype(np.uint8), np.ones((3, 3), np.uint8))
    return cv2.inpaint(photo, strands, 3, cv2.INPAINT_TELEA)


def head_box(quad: np.ndarray, size: tuple[int, int], scale: float = 1.6, aspect: float = 3 / 4) -> tuple[int, int, int, int]:
    """A 3:4 head-and-shoulders window (x0, y0, x1, y1) of the photo around the aligned crop's square,
    a little lower than its centre (room for the neck and shoulders), kept inside the photo."""
    w, h = size
    centre = quad.mean(axis=0)
    side = float(np.hypot(*(quad[3] - quad[0])))
    bw = side * scale
    bh = bw / aspect
    if bh > h:  # the photo is not tall enough: as tall as it is
        bh, bw = float(h), h * aspect
    if bw > w:
        bw, bh = float(w), w / aspect
    cx, cy = centre[0], centre[1] + side * 0.15
    x0 = int(round(min(max(cx - bw / 2, 0), w - bw)))
    y0 = int(round(min(max(cy - bh / 2, 0), h - bh)))
    return x0, y0, x0 + int(round(bw)), y0 + int(round(bh))
