"""Styling comments and practical hints (SFR-033).

Built only from facts the score already measured (component notes, the
garment's real colours, the user's skin tone, body shape and occasion), so a
hint can never claim something the scoring didn't check. Deliberately
template-based rather than LLM-written: same input, same advice, nothing
invented (spec §23.25).
"""

from __future__ import annotations

import re
from datetime import date

from shared.color_harmony import extract_colors, pairing_suggestions
from shared.occasion import usual_garments
from services.scoring.formula import Component

BODY_TIPS = {  # shape -> (tip for women, tip for men)
    "pear": ("Balance a pear shape with detail at the shoulders — an embroidered neckline or structured top.",
             "A structured shoulder (a waistcoat or tailored jacket) balances wider hips."),
    "apple": ("A V-neck or a straight, longer kameez draws the eye down and lengthens an apple shape.",
              "A straight, longer kurta or an open jacket draws the eye down and lengthens the frame."),
    "hourglass": ("Keep the waist defined — a belt or a fitted cut shows off an hourglass shape.",
                  "A tailored, fitted cut shows off a balanced frame."),
    "rectangle": ("Layers, a peplum or a belt add shape to a rectangle frame.",
                  "Layering — a waistcoat or an open jacket — adds shape to a straight frame."),
    "inverted": ("Wider-leg trousers or an A-line hem balance broader shoulders.",
                 "Straight or relaxed trousers balance broad shoulders; avoid very skinny fits."),
    "trapezoid": ("Most cuts suit this frame; a tailored fit at the shoulders looks sharpest.",
                  "Most cuts suit a trapezoid frame; a tailored fit at the shoulders looks sharpest."),
    # men's shapes in onboarding (21 Nov 2026); "inverted" above is checked first, so an
    # inverted triangle never gets the triangle tip
    "triangle": ("Balance a triangle shape with detail at the shoulders, like an embroidered neckline.",
                 "A structured shoulder (a waistcoat or blazer) and darker trousers balance a wider middle."),
    "oval": ("A V-neck or a straight, longer kameez draws the eye down and lengthens the frame.",
             "A straight, longer kurta, vertical lines and an open waistcoat lengthen an oval frame."),
}


# Pakistani dressing know-how (23 Nov 2026, from Pakistani brand guides and wedding-guest guides:
# Alkaram Studio, Studio by TCS, Naqshi, Sapphire; see docs/memory.md). Template text over facts the
# app knows (event, height, weight, the garment's words, the month), never invented.
EASTERN_WORDS = re.compile(r"\b(kurta|kurti|kameez|shalwar|salwar|sherwani|prince coat|waistcoat|lawn|"
                           r"khaddar|karandi|\d\s*-?\s*(pc|pcs|piece)|suit|frock|anarkali)\b", re.I)
HEAVY_FABRIC = re.compile(r"\b(khaddar|karandi|velvet|wool|woollen|pashmina|marina|corduroy|fleece)\b", re.I)
LIGHT_FABRIC = re.compile(r"\b(lawn|voile|chiffon|cambric)\b", re.I)
EVENT_TIPS = {  # occasion -> (women, men)
    "mehndi": ("Mehndi is bright and relaxed: yellow, orange, green or fuchsia in a light fabric works best.",
               "Mehndi is relaxed: a bright or pastel kurta, with a colourful waistcoat if you want more."),
    "mayun": ("Mayun is usually yellow or orange and simple; keep the embroidery light.",
              "Mayun is simple: a yellow, white or light kurta shalwar."),
    "baraat": ("Baraat is the most formal day: rich colours and heavy embroidery, but leave red to the bride.",
               "Baraat is the most formal day: a sherwani or prince coat, or an embroidered waistcoat over the kurta."),
    "walima": ("Walima is softer and elegant: pastel or light shades with fine embroidery.",
               "Walima is softer: a well-fitted Western suit or a light waistcoat suit works well."),
}


def event_tip(occasion: str | None, is_female: bool) -> str | None:
    tips = EVENT_TIPS.get((occasion or "").lower())
    return (tips[0] if is_female else tips[1]) if tips else None


def length_tip(profile: dict, is_female: bool, text: str) -> str | None:
    """Kameez or kurta length and cut for the shopper's height and build."""
    h, w = profile.get("height_cm"), profile.get("weight_kg")
    eastern = bool(EASTERN_WORDS.search(text))
    if h and w and w / (h / 100) ** 2 >= 27:
        if eastern:
            return ("A straight cut with a little ease at the middle, ending mid-thigh to knee, flatters most: never "
                    "tight across the belly; a centre placket or vertical embroidery lengthens.")
        return "Solid, darker colours and vertical lines in a straight (not skinny) fit give a longer, leaner line."
    if not (h and eastern):
        return None
    short, tall = (157, 172) if is_female else (167, 183)
    if h < short:
        return ("At your height, a straight kameez just below the knee with vertical embroidery, and the shalwar "
                "or trousers in the same colour, adds height." if is_female else
                "A kurta ending between mid-thigh and the knee, with a band collar and a placket, keeps you tall; "
                "skip very long, loose kurtas.")
    if h >= tall:
        return ("Your height carries a long kameez or an anarkali beautifully; calf length looks elegant."
                if is_female else "Your height carries a longer kurta (below the knee) or a sherwani very well.")
    return None


def season_tip(text: str, today: date | None = None) -> str | None:
    """The fabric against Pakistan's weather: lawn and cotton Apr-Sep, khaddar, karandi and wool Nov-Feb."""
    month = (today or date.today()).month
    if month in (4, 5, 6, 7, 8, 9) and HEAVY_FABRIC.search(text):
        return "This fabric is warm for the season: lawn or cotton will be much cooler until the weather turns."
    if month in (11, 12, 1, 2) and LIGHT_FABRIC.search(text):
        return "Lawn is light for winter: layer it with a shawl, or pick khaddar or karandi for warmth."
    return None


def overall_comment(score: float) -> str:
    if score >= 85:
        return "This look really works for you."
    if score >= 70:
        return "A strong look — a couple of small tweaks would perfect it."
    if score >= 55:
        return "A decent look; the hints below would lift it."
    return "This combination isn't doing you justice yet — see what to change below."


def comments(components: list[Component]) -> list[str]:
    """One comment per component, strongest first (SFR-033 "AI-generated comments")."""
    return [c.note for c in sorted(components, key=lambda c: -c.score) if c.note]


def hints(components: list[Component], product: dict, profile: dict, occasion: str | None,
          fit_status: str, gender: str | None) -> list[str]:
    """Practical, specific things to do — weakest part of the look first."""
    by_key = {c.key: c for c in components}
    out: list[str] = []

    if fit_status == "small":
        out.append("Go one size up — a garment that's tight pulls at the seams and spoils the drape.")
    elif fit_status == "big":
        out.append("Go one size down, or have it tailored at the shoulders and waist.")

    occ = by_key.get("occasion")
    if occasion and occ and occ.score <= 30:
        usual = usual_garments(occasion)
        if usual:
            out.append(f"For {occasion}, people usually wear {', '.join(usual[:3])} — consider one of those instead.")

    is_female = (gender or "").lower() == "female"
    text = " ".join(str(product.get(k) or "") for k in ("title", "category")) + " " + " ".join(product.get("tags") or [])
    for tip in (event_tip(occasion, is_female) if not (occ and occ.score <= 30) else None,
                length_tip(profile, is_female, text)):
        if tip:
            out.append(tip)

    colours = extract_colors(product)
    pairs = pairing_suggestions(colours, profile.get("skin_tone"))
    if colours and pairs:
        accents = "a dupatta, shoes or jewellery" if (gender or "").lower() == "female" \
            else "shoes, a waistcoat or a watch strap"
        out.append(f"Pair the {colours[0]} with {' or '.join(pairs)} accents — {accents}.")
    colour = by_key.get("colour")
    if colour and colour.known and colour.score < 50:
        out.append("Bring a flattering colour near your face (a scarf, collar or dupatta) to lift the look.")

    hair = by_key.get("hairstyle")
    if hair and hair.score < 45:
        out.append("Try the hairstyle SmartFit ranked first for your face shape — it will balance this outfit better.")

    body = (profile.get("body_type") or "").lower()
    tip = next((t[0] if is_female else t[1] for shape, t in BODY_TIPS.items() if shape in body), None)
    if tip:
        out.append(tip)

    style = by_key.get("style")
    if style and style.known and style.score <= 45:
        prefs = [s for s in profile.get("style_preferences") or [] if isinstance(s, str)]
        if prefs:
            out.append(f"To keep it closer to your {prefs[0]} style, add one {prefs[0]} piece or accessory.")
    season = season_tip(text)
    if season:
        out.append(season)
    return out[:6]
