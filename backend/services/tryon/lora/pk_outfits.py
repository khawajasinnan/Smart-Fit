"""Pakistani outfits for the try-on retraining (25 Nov 2026).

Standalone (stdlib + numpy): it runs on this PC (build_pakistani_pack.py) and on Kaggle
(prepare_pack.py). It holds:

- OUTFITS: the outfits the user asked for, in matching order (the rare ones first), each with how
  many store products to take, how many training pairs one product may give, and, for the photos
  the user collects (no store record), the try-on slot, the lower piece's cut and the caption.
- classify(): a store product's outfit, or None (unstitched fabric, headwear, children's clothes).
- choose_pairs(): from one product's photos, which photo is the person wearing it (full length,
  facing the camera) and which shows the garment, so a pair never uses the same photo twice.
- balance(): the rare outfits repeated (a little) so a few hundred kurtas don't drown 8 ghararas.
- dhash() / near_duplicates(): the same photo saved twice by a store is one photo.
- pk_gate(): promote the new adapter only if it is better on the Pakistani held-out pairs and not
  worse on the reference pairs (VITON-HD / DressCode: the live adapter's strength).

Turbans and other headwear are left out on purpose (the user's decision): the try-on paints
clothes from the neck down and never the head.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

SLOTS = ("upper_body", "lower_body", "dresses")


@dataclass(frozen=True)
class Outfit:
    key: str
    label: str
    pattern: str  # regex on "name category", lower case
    gender: str | None  # "women" / "men": only that gender's products; None: both
    cap: int  # store products at most
    pairs: int  # training pairs one product (or collected set) may give
    collect: bool  # the user collects photos of it too (too few in the stores)
    slot: str  # IDM-VTON's slot for a collected set
    bottom: str | None  # the lower piece's cut for a collected set (person_keep.BOTTOM_CUTS), None = none named
    caption: str  # caption for a collected set without a name of its own


ALL = 100_000
OUTFITS: tuple[Outfit, ...] = (
    Outfit("gharara", "Gharara", r"\bghara+ra", "women", ALL, 3, True, "dresses", "gharara",
           "embroidered kameez with gharara and dupatta"),
    Outfit("sharara", "Sharara", r"\bshara+ra", "women", ALL, 3, True, "dresses", "sharara",
           "embroidered kameez with sharara and dupatta"),
    Outfit("lehenga", "Lehenga", r"\blehe?nga|\blehnga|\bghagra", "women", ALL, 3, True, "dresses", "lehenga",
           "embroidered lehenga choli with dupatta"),
    Outfit("saree", "Saree", r"\bsaree|\bsari\b", "women", ALL, 3, True, "dresses", "saree",
           "saree with blouse"),
    Outfit("dhoti_chola", "Dhoti / chola", r"\bdhoti|\bchola\b|\bchoga\b", None, ALL, 3, True, "dresses", "shalwar",
           "chola kurta with dhoti"),
    Outfit("balochi", "Balochi", r"\bbalochi|\bbaloch\b|\bbaluchi", None, ALL, 3, True, "dresses", "shalwar",
           "balochi embroidered dress with wide shalwar"),
    Outfit("sindhi", "Sindhi", r"\bsindhi|\bajrak|\brilli\b|\bralli\b", None, ALL, 3, True, "dresses", "shalwar",
           "sindhi embroidered dress with mirror work and shalwar"),
    Outfit("punjabi", "Punjabi", r"\bphulkari|\bpunjabi|\bpatiala|\btehmad|\blacha\b", None, ALL, 3, True, "dresses",
           "shalwar", "punjabi kurta with patiala shalwar"),
    Outfit("gilgiti", "Gilgiti / Chitrali", r"\bgilgit|\bhunza|\bchitral|\bkalash|\bwakhi", None, ALL, 3, True,
           "dresses", "shalwar", "gilgiti embroidered dress with shalwar"),
    Outfit("pant_coat", "Pant coat (2/3-piece suit, tie)",
           r"\b(two|three|2|3)[- ]?(piece|pc|pcs) suit|\bblazer|\btuxedo|\bpant[- ]?coat|\bcoat[- ]?pant|\bsuit with tie",
           "men", 220, 2, True, "dresses", "straight", "three piece suit with waistcoat, shirt and tie"),
    Outfit("sherwani", "Sherwani / prince coat", r"\bsherwani|\bprince ?coat|\bachkan", "men", 220, 2, True,
           "dresses", "straight", "embroidered sherwani with trousers"),
    Outfit("womens_suit", "Women's 2/3-piece suit",
           r"\b(2|3|two|three)[- ]?(pc|pcs|piece)\b|\bsuit\b|\bkameez|\bqameez|\bshalwar|\bsalwar|\bkurti\b|\bpret\b"
           r"|\bfrock\b|\banarkali|\bpeshwas|\bangrakha", "women", 650, 1, False, "dresses", "shalwar",
           "embroidered kameez with shalwar and dupatta"),
    Outfit("shalwar_kameez", "Shalwar kameez", r"\bshal?wa+r|\bsalwar|\bkameez|\bqameez", "men", 650, 1, False,
           "dresses", "shalwar", "plain kameez shalwar"),
    Outfit("kurta", "Kurta", r"\bkurta", None, 350, 1, False, "upper_body", None, "kurta"),
    Outfit("hoodie", "Hoodie", r"\bhood(ie|y)|\bsweatshirt", None, 260, 1, False, "upper_body", None, "hoodie"),
    Outfit("jeans", "Jeans", r"\bjeans?\b|\bdenim (pants?|trousers?)", None, 200, 1, False, "lower_body", "straight",
           "jeans"),
    Outfit("tshirt", "T-shirt / polo", r"\bt-?shirts?\b|\btees?\b|\bpolo\b", None, 300, 1, False, "upper_body", None,
           "t-shirt"),
    Outfit("shirt", "Shirt (pant-shirt)", r"\bshirts?\b", None, 400, 1, False, "upper_body", None, "shirt"),
    Outfit("western_top", "Western top", r"\bcrop ?tops?\b|\btops?\b|\bblouse|\btank\b|\bcami(sole)?\b|\bbodysuit",
           "women", 300, 1, False, "upper_body", None, "top"),
    Outfit("trousers", "Trousers / pants", r"\btrousers?\b|\bpants?\b|\bchinos?\b|\bcargos?\b|\bjoggers?\b", None, 300,
           1, False, "lower_body", "straight", "trousers"),
)
BY_KEY = {o.key: o for o in OUTFITS}

# Never training data: cloth that isn't sewn yet, things worn on the head or feet, children's clothes
# (the app is for 15 and over), and accessories.
_SKIP = re.compile(
    r"\bunstitched|\bfabric\b|\bshawls?\b|\bstoles?\b|\bturban|\bpagg|\bpagri|\bpugg|\bsafa\b|\bkullah|\btopi\b|\bcaps?\b"
    r"|\bhats?\b|\bpakol|\bsocks?\b|\bshoes?\b|\bkhussa|\bchappal|\bsandals?\b|\bscarf|\bkids?\b|\bboys?\b|\bgirls?\b"
    r"|\bbaby\b|\binfant|\btoddler|\bjunior|\bmasks?\b|\bbags?\b|\bjewel|\bbelts?\b|\bneck ?ties?\b|\bbow ?ties?\b")


def classify(name: str, category: str | None, gender: str | None) -> str | None:
    """The product's outfit key (OUTFITS, first match wins), or None when it is no training material."""
    text = f"{name} {category or ''}".lower()
    if _SKIP.search(text):
        return None
    for o in OUTFITS:
        if o.gender and gender not in (o.gender, "unisex"):
            continue
        if re.search(o.pattern, text):
            return o.key
    return None


# ── photos of one product → (person, garment) pairs ─────────────────────────────────────────────
# OpenPose's 18 COCO keypoints, as IDM-VTON's preprocess returns them (384x512 frame).
NOSE, R_SHOULDER, L_SHOULDER, R_HIP, L_HIP = 0, 2, 5, 8, 11
R_KNEE, L_KNEE, R_ANKLE, L_ANKLE = 9, 12, 10, 13
FRAME_W, FRAME_H = 384, 512
MIN_SHOULDERS = 0.12  # shoulder width as a share of the frame's width: narrower = a side view


def _seen(kp, i: int) -> bool:
    return kp is not None and len(kp) > i and bool(np.asarray(kp[i]).any())


def facing_front(kp) -> bool:
    """Both shoulders found, wide apart, the person's right shoulder on the picture's left."""
    if not (_seen(kp, R_SHOULDER) and _seen(kp, L_SHOULDER)):
        return False
    rx, lx = float(kp[R_SHOULDER][0]), float(kp[L_SHOULDER][0])
    return lx - rx >= MIN_SHOULDERS * FRAME_W


def full_length(kp, slot: str, legs: bool) -> bool:
    """Enough of the body for the slot: shoulders and hips for a top; the knees too for trousers or a
    full outfit; the ankles too when the outfit covers the legs (`legs`: the leg area is painted)."""
    if not (_seen(kp, R_HIP) or _seen(kp, L_HIP)):
        return False
    if slot != "lower_body" and not facing_front(kp):
        return False
    if slot == "upper_body":
        return True
    if not (_seen(kp, R_KNEE) or _seen(kp, L_KNEE)):
        return False
    return not legs or _seen(kp, R_ANKLE) or _seen(kp, L_ANKLE)


def _height(kp) -> float:
    ys = [float(p[1]) for p in np.asarray(kp) if np.asarray(p).any()]
    return (max(ys) - min(ys)) if ys else 0.0


@dataclass
class View:
    """One photo of a product, as the Kaggle preparation saw it."""
    name: str
    kp: object = None  # (18, 2) keypoints in the 384x512 frame, or None (nobody found)
    flat: bool = False  # the garment alone (flat-lay, hanger, mannequin): no person in it
    garment_ok: bool = True  # the garment could be cut out of it (model photos only)


def choose_pairs(views: list[View], slot: str, legs: bool, max_pairs: int) -> list[tuple[str, str]]:
    """(person photo, garment photo) pairs of one product, best first, never the same photo twice in a
    pair. Person: full length for the slot and facing the camera, tallest first. Garment: a photo of
    the garment alone first (the app's own first choice), else another front-facing model photo the
    garment could be cut from; different pairs use different garment photos while there are some."""
    persons = sorted((v for v in views if not v.flat and full_length(v.kp, slot, legs)),
                     key=lambda v: (-_height(v.kp), v.name))
    flats = [v for v in views if v.flat]
    models = sorted((v for v in views if not v.flat and v.garment_ok and facing_front(v.kp)),
                    key=lambda v: (-_height(v.kp), v.name))
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for p in persons:
        if len(pairs) >= max_pairs:
            break
        options = [g for g in flats + models if g.name != p.name]
        if not options:
            continue
        fresh = [g for g in options if g.name not in used]
        g = (fresh or options)[0]
        used.add(g.name)
        pairs.append((p.name, g.name))
    return pairs


# ── near-duplicate photos ────────────────────────────────────────────────────────────────────────
def dhash(gray: np.ndarray, size: int = 8) -> int:
    """Difference hash of a greyscale picture (any size): 64 bits, close for the same photo resized or
    recompressed."""
    from PIL import Image

    small = np.asarray(Image.fromarray(np.asarray(gray, dtype=np.uint8)).resize((size + 1, size), Image.BILINEAR),
                       dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def near_duplicates(hashes: list[int], max_bits: int = 6) -> set[int]:
    """Indexes of photos that repeat an earlier one (Hamming distance <= max_bits)."""
    drop: set[int] = set()
    for i, h in enumerate(hashes):
        if i in drop:
            continue
        for j in range(i + 1, len(hashes)):
            if j not in drop and bin(h ^ hashes[j]).count("1") <= max_bits:
                drop.add(j)
    return drop


# ── data balance ─────────────────────────────────────────────────────────────────────────────────
FLOOR = 120  # an outfit with fewer training samples than this is repeated ...
MAX_REPEAT = 3  # ... at most this many times in all (more would only teach those few photos by heart)


def balance(records: list[dict], floor: int = FLOOR, max_repeat: int = MAX_REPEAT) -> list[dict]:
    """The training records with the rare outfits' records repeated up to `floor` samples (at most
    `max_repeat` copies of each). Records carry "outfit"; replay records (no outfit) stay once."""
    by: dict[str, list[dict]] = {}
    for r in records:
        by.setdefault(r.get("outfit") or "", []).append(r)
    out: list[dict] = []
    for key, rs in by.items():
        copies = 1 if not key else max(1, min(max_repeat, -(-floor // max(1, len(rs)))))
        out.extend(rs * copies)
    return out


def heldout_count(n_groups: int) -> int:
    """Products (or collected sets) of one outfit kept out of training for the evaluation."""
    if n_groups >= 40:
        return 3
    if n_groups >= 12:
        return 2
    return 1 if n_groups >= 6 else 0


# ── promotion ────────────────────────────────────────────────────────────────────────────────────
GATE_TOLERANCE = 0.002  # LPIPS / SSIM noise between two runs on the same pairs (feedback_pack)


def pk_gate(pk: dict, ref: dict | None, tol: float = GATE_TOLERANCE) -> tuple[bool, list[str]]:
    """Promote the new adapter? `pk` / `ref`: eval_lora.py summaries run with --baseline-adapter (base_* =
    the live adapter, lora_* = the new one) on the Pakistani held-out pairs and on the reference pairs
    (VITON-HD test pairs, plus DressCode held-out pairs when that pack was attached: the live adapter's
    own kind of data). Yes only if, on the Pakistani pairs, LPIPS is lower and SSIM not lower, and on
    the reference pairs neither is worse (within run-to-run noise)."""
    why: list[str] = []
    try:
        dl, ds = pk["lora_lpips"] - pk["base_lpips"], pk["lora_ssim"] - pk["base_ssim"]
    except (KeyError, TypeError):
        return False, ["the Pakistani evaluation is incomplete"]
    ok = True
    if dl >= 0:
        ok = False
        why.append(f"Pakistani outfits not better: LPIPS {pk['base_lpips']:.4f} -> {pk['lora_lpips']:.4f}")
    elif ds < -tol:
        ok = False
        why.append(f"Pakistani outfits less faithful: SSIM {pk['base_ssim']:.4f} -> {pk['lora_ssim']:.4f}")
    else:
        why.append(f"Pakistani outfits better: LPIPS {dl:+.4f}, SSIM {ds:+.4f}")
    if ref is None:
        return False, why + ["the reference check did not run"]
    try:
        cl, cs = ref["lora_lpips"] - ref["base_lpips"], ref["lora_ssim"] - ref["base_ssim"]
    except (KeyError, TypeError):
        return False, why + ["the reference evaluation is incomplete"]
    if cl > tol or cs < -tol:
        ok = False
        why.append(f"reference pairs worse: LPIPS {cl:+.4f}, SSIM {cs:+.4f}")
    else:
        why.append(f"reference pairs not worse: LPIPS {cl:+.4f}, SSIM {cs:+.4f}")
    return ok, why
