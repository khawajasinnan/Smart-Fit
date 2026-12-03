"""Which cuts suit which face shape, and which hair colours suit which skin (3 Dec 2026, the user: "it is not
suggesting the correct recommendation according to the skin tone and not according to the face structure").

The catalog's own suitability came from measuring each reference's hair mask (top volume, side width) and
some names were wrong; a stylist's table by name is clearer and covers the gallery's extra styles too. The
rules are the usual ones salons give:

* round: height on top, short or tight sides, angles; not round, chin-length volume
* square: soft texture, side parts, layers to soften the jaw; not blunt boxy cuts
* oblong (long): width at the sides, fringes / bangs to shorten the face; not tall tops or long sleek hair
* heart: fullness at the jaw, side-swept fringes, chin-to-shoulder lengths; not big volume on top
* diamond: fringes and fullness at forehead and jaw; not flat or tall sides
* oval: almost anything; balanced cuts shown first

Keywords are matched in the style's lower-case name.
"""

from __future__ import annotations

# (gender, face shape) -> (good keywords, bad keywords, why the good ones suit)
RULES: dict[tuple[str, str], tuple[tuple[str, ...], tuple[str, ...], str]] = {
    ("male", "round"): (("pompadour", "quiff", "faux hawk", "undercut", "spiky", "slick", "side part", "fade", "top knot"),
                        ("buzz", "bowl", "curly mop", "mop top", "curtain", "middle part"),
                        "Height on top and short sides make a round face look longer and sharper"),
    ("male", "square"): (("textured", "crop", "side part", "fade", "slick", "messy", "taper", "quiff", "buzz"),
                         ("middle part", "bowl"),
                         "Texture and a side part suit your strong jaw"),
    ("male", "oblong"): (("fringe", "crop", "curtain", "side-swept", "mop", "messy", "flow", "waves", "medium"),
                         ("pompadour", "spiky", "faux hawk", "top knot", "high"),
                         "A fringe and width at the sides balance a longer face"),
    ("male", "heart"): (("fringe", "side-swept", "curtain", "flow", "medium", "textured", "layered", "waves"),
                        ("pompadour", "spiky", "faux hawk", "buzz", "undercut"),
                        "A fringe and fuller sides balance a wider forehead"),
    ("male", "diamond"): (("fringe", "textured", "curtain", "flow", "side-swept", "quiff", "crop", "layered"),
                          ("buzz", "spiky"),
                          "Fullness at the forehead and a fringe soften wide cheekbones"),
    ("male", "oval"): (("quiff", "side part", "pompadour", "crop", "undercut", "fade", "slick", "textured"),
                       (),
                       "An oval face suits almost every cut; balanced classics first"),
    ("female", "round"): (("long layers", "asymmetric", "side-swept", "side-parted", "high ponytail", "face-framing",
                           "lob", "butterfly", "long straight", "half-up"),
                          ("short curly", "pixie bob", "short bob", "bob with bangs", "blunt bangs"),
                          "Length below the chin and side parts make a round face look longer"),
    ("female", "square"): (("waves", "butterfly", "layers", "side-swept", "curtain", "curls", "soft", "feathered"),
                           ("blunt", "bob with bangs", "sleek middle part"),
                           "Soft waves and layers soften a strong jaw"),
    ("female", "oblong"): (("bangs", "bob", "waves", "curls", "shag", "curtain", "feathered", "lob"),
                           ("sleek long", "long straight", "high ponytail", "slicked"),
                           "Bangs and width at the sides shorten a longer face"),
    ("female", "heart"): (("lob", "bob", "side-swept", "waves", "shoulder", "curtain", "layered"),
                          ("high ponytail", "slicked", "pixie"),
                          "Fullness at the jaw balances a wider forehead"),
    ("female", "diamond"): (("bangs", "side-swept", "lob", "curtain", "half-up", "layers", "waves"),
                            ("slicked", "sleek middle part", "high ponytail"),
                            "Bangs and fullness at the jaw soften wide cheekbones"),
    ("female", "oval"): (("layers", "waves", "lob", "bob", "butterfly", "curtain", "long"),
                         (),
                         "An oval face suits almost every cut; soft, balanced styles first"),
}

GOOD, BAD = 0.35, -0.35


def shape_fit(name: str, gender: str, face_shape: str | None) -> tuple[float, str | None]:
    """(score change, why it suits) for a style on this face; (0, None) when the table says nothing."""
    rule = RULES.get((gender, face_shape or ""))
    if rule is None:
        return 0.0, None
    good, bad, why = rule
    n = name.lower()
    if any(k in n for k in bad):
        return BAD, None
    if any(k in n for k in good):
        return GOOD, why
    return 0.0, None


# skin undertone (the profile's) -> hair colours that suit it
COLOUR_TIPS = {
    "warm": "Your warm skin tone suits warm hair colours: chestnut, golden brown or soft caramel highlights.",
    "cool": "Your cool skin tone suits cool hair colours: jet black, ash brown or a deep burgundy tint.",
    "neutral": "Your neutral skin tone suits most colours: soft black, dark chocolate or subtle brown highlights.",
}
# skin depth (the profile's skin tone) when the undertone isn't known
DEPTH_TIPS = {
    "deep": "Rich dark shades suit deep skin best: natural black, espresso or dark chocolate brown.",
    "medium": "Medium skin glows with warm dark shades: dark brown, chestnut or subtle caramel highlights.",
    "light": "Light skin suits soft shades: light-to-medium brown, honey or ash tones.",
}


def colour_tip(skin_undertone: str | None, skin_tone: str | None) -> str | None:
    """A hair-colour suggestion from the profile's skin undertone (or, without it, its skin tone)."""
    u = (skin_undertone or "").strip().lower()
    for key, tip in COLOUR_TIPS.items():
        if key in u:
            return tip
    t = (skin_tone or "").strip().lower()
    if any(k in t for k in ("deep", "dark", "ebony", "type v")):  # "type v" also matches "type vi"
        return DEPTH_TIPS["deep"]
    if any(k in t for k in ("light", "fair", "pale", "type i")) and "type iv" not in t and "type iii" not in t:
        return DEPTH_TIPS["light"]
    if any(k in t for k in ("medium", "olive", "tan", "wheat", "brown", "type iii", "type iv")):
        return DEPTH_TIPS["medium"]
    return None
