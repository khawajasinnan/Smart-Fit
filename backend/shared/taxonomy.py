"""Build search context from user profile + chat messages.

Includes a comprehensive taxonomy of Pakistani clothing for both men and women,
strict category mapping, and multi-word garment preservation.
"""

import re

from shared.culture_styles import culture_words

from shared.schemas.recommendation import UserProfileInput
from shared.brands import PAKISTANI_BRANDS, normalize_gender
from shared.feed_brands import FEED_BRANDS

# Garments that are exclusively for one gender in Pakistani fashion context
GENDER_EXCLUSIVE_GARMENTS = {
    "male": {
        "pent coat", "pentcoat", "two-piece-suit", "three-piece-suit",
        "sherwani", "prince coat", "prince-coat", "kurta pajama", "kurta-pajama",
        "groom", "groom-suit",
    },
    "female": {
        "kurti", "lawn suit", "lawn-suit", "gharara", "sharara",
        "lehenga", "bridal", "abaya", "anarkali", "saree", "sari",
        "frock", "maxi dress", "maxi-dress",
    },
}

# Female alternatives when a female user asks for male garments
FEMALE_ALTERNATIVES = {
    "pent coat": ["trouser suit", "co-ord set", "formal pret", "party wear"],
    "two-piece-suit": ["trouser suit", "co-ord set", "formal pret", "party wear"],
    "three-piece-suit": ["trouser suit", "co-ord set", "formal pret", "luxury pret"],
    "sherwani": ["bridal lehenga", "formal pret", "party wear", "luxury pret"],
    "prince coat": ["formal pret", "luxury pret", "party wear"],
    "kurta pajama": ["kurti", "lawn suit", "pret", "casual eastern"],
}

# Male alternatives when a male user asks for female garments
MALE_ALTERNATIVES = {
    "kurti": ["kurta pajama", "shalwar kameez", "casual shirt"],
    "lawn suit": ["shalwar kameez", "kurta pajama"],
    "gharara": ["sherwani", "prince coat", "waistcoat"],
    "sharara": ["sherwani", "prince coat", "waistcoat"],
    "lehenga": ["sherwani", "prince coat", "pent coat"],
    "bridal": ["sherwani", "groom suit", "prince coat"],
    "abaya": ["kurta pajama", "shalwar kameez"],
}


def gender_garment_conflict(gender: str, garment: str) -> dict | None:
    """Check if a garment conflicts with the user's gender.
    
    Returns None if no conflict, or a dict with:
      - conflict: True
      - message: user-friendly warning
      - alternatives: list of suggested alternatives
    """
    gender = (gender or "").lower().strip()
    garment_lower = (garment or "").lower().strip()
    if not garment_lower:
        return None  # nothing asked for yet (e.g. Home's "Trending for you")
    
    if gender == "female":
        male_garments = GENDER_EXCLUSIVE_GARMENTS.get("male", set())
        if garment_lower in male_garments:
            alts = FEMALE_ALTERNATIVES.get(garment_lower, ["trouser suit", "party wear", "formal pret"])
            return {
                "conflict": True,
                "message": f"You've selected Female in your profile, and '{garment}' is typically a men's outfit in Pakistani fashion. Would you like to see women's alternatives instead?",
                "alternatives": alts,
            }
    elif gender == "male":
        female_garments = GENDER_EXCLUSIVE_GARMENTS.get("female", set())
        if garment_lower in female_garments:
            alts = MALE_ALTERNATIVES.get(garment_lower, ["shalwar kameez", "pent coat", "kurta pajama"])
            return {
                "conflict": True,
                "message": f"You've selected Male in your profile, and '{garment}' is typically a women's outfit. Would you like to see men's alternatives instead?",
                "alternatives": alts,
            }
    return None

# ──────────────────────────────────────────────────────────────────────────────
# COMPREHENSIVE PAKISTANI OUTFIT TAXONOMY
# Maps user-friendly terms → canonical category key used for strict filtering.
# ──────────────────────────────────────────────────────────────────────────────

# fmt: off
CATEGORY_MAP: dict[str, str] = {
    # ── MEN — Eastern / Traditional ──
    "shalwar kameez":         "shalwar-kameez",
    "pathani":                "shalwar-kameez",
    "pathani suit":           "shalwar-kameez",
    "kabuli":                 "shalwar-kameez",
    "kameez":                 "shalwar-kameez",
    "qameez":                 "shalwar-kameez",
    "shalwar qameez":         "shalwar-kameez",
    "salwar kameez":          "shalwar-kameez",
    "salwar qameez":          "shalwar-kameez",
    "kameez shalwar":         "shalwar-kameez",
    "qameez shalwar":         "shalwar-kameez",
    "kurta shalwar":          "kurta-pajama",
    "kurta pajama":           "kurta-pajama",
    "kurta trouser":          "kurta-pajama",
    "kurta and pajama":       "kurta-pajama",
    "kurta and trouser":      "kurta-pajama",
    "kurta":                  "kurta",
    "waist coat":             "waistcoat",
    "waistcoat":              "waistcoat",
    "waist coat set":         "waistcoat",
    "waistcoat set":          "waistcoat",
    "kurta waist coat":       "waistcoat",
    "kurta waistcoat":        "waistcoat",
    "kurta waist coat set":   "waistcoat",
    "kurta waistcoat set":    "waistcoat",
    "men's inner vest":      "men-vest",
    "mens inner vest":       "men-vest",
    "men's vest":            "men-vest",
    "mens vest":             "men-vest",
    "men vest":              "men-vest",
    "vest for men":          "men-vest",
    "vests for men":         "men-vest",
    "west for men":          "men-vest",
    "undershirt":            "men-vest",
    "undershirts":           "men-vest",
    "inner vest":            "men-vest",
    "inner vests":           "men-vest",
    "sherwani":               "sherwani",
    "achkan":                 "sherwani",
    "prince coat":            "prince-coat",
    "achkan coat":            "prince-coat",
    "nehru jacket":           "prince-coat",

    # ── MEN — Western / Formal ──
    "pent coat":              "two-piece-suit",
    "pent coat two piece":    "two-piece-suit",
    "two piece suit":         "two-piece-suit",
    "two piece pent coat":    "two-piece-suit",
    "2 piece suit":           "two-piece-suit",
    "suit":                   "two-piece-suit",
    "formal suit":            "two-piece-suit",
    "three piece suit":       "three-piece-suit",
    "3 piece suit":           "three-piece-suit",
    "pent coat three piece":  "three-piece-suit",
    "three piece pent coat":  "three-piece-suit",
    "3 piece pent coat":      "three-piece-suit",
    "pent coat 3 piece":      "three-piece-suit",
    "trouser and shirt":      "casual-trouser-shirt",
    "shirt and trouser":      "casual-trouser-shirt",
    "trouser shirt":          "casual-trouser-shirt",
    "shirt trouser":          "casual-trouser-shirt",
    "blazer":                 "blazer",
    "sport coat":             "blazer",
    "blazer trouser":         "blazer",
    "formal shirt":           "formal-shirt",
    "dress shirt":            "formal-shirt",
    "casual shirt":           "casual-shirt",
    "shirt":                  "casual-shirt",
    "polo":                   "polo-shirt",
    "polo shirt":             "polo-shirt",
    "drop shoulder t-shirt":   "t-shirt",
    "drop shoulder t-shirts":  "t-shirt",
    "drop shoulder tshirt":    "t-shirt",
    "drop shoulder tshirts":   "t-shirt",
    "drop shoulder tee":       "t-shirt",
    "t-shirt":                "t-shirt",
    "t-shirts":               "t-shirt",
    "tshirt":                 "t-shirt",
    "tshirts":                "t-shirt",
    "tee":                    "t-shirt",
    "tee shirt":              "t-shirt",
    "tee shirts":             "t-shirt",
    "t shirt":                "t-shirt",
    "t shirts":               "t-shirt",
    "trouser":                "trouser",
    "trousers":               "trouser",
    "pant":                   "trouser",
    "pants":                  "trouser",
    "chinos":                 "chinos",
    "jeans":                  "jeans",
    "denim":                  "jeans",
    "jacket":                 "jacket",
    "bomber jacket":          "jacket",
    "hoodie":                 "hoodie",
    "sweater":                "sweater",
    "pullover":               "sweater",
    "cardigan":               "sweater",
    "coat":                   "coat",
    "overcoat":               "coat",
    "parka":                  "coat",
    "shorts":                 "shorts",
    # 29 Nov 2026: every-day kinds that matched nothing (or the wrong thing: "denim jacket" was jeans,
    # "pathani suit" and "night suit" were men's two-piece suits)
    "denim jacket":           "jacket",
    "jean jacket":            "jacket",
    "leather jacket":         "jacket",
    "puffer":                 "jacket",
    "puffer jacket":          "jacket",
    "gilet":                  "jacket",
    "windbreaker":            "jacket",
    "raincoat":               "jacket",
    "rain coat":              "jacket",
    "varsity jacket":         "jacket",
    "shrug":                  "sweater",
    "cargo":                  "trouser",
    "cargo pants":            "trouser",
    "cargo trousers":         "trouser",
    "tuxedo":                 "two-piece-suit",
    "tracksuit":              "tracksuit",
    "tracksuits":             "tracksuit",
    "track suit":             "tracksuit",
    "jogging suit":           "tracksuit",
    "sweatsuit":              "tracksuit",
    "joggers":                "joggers",
    "jogger":                 "joggers",
    "jogger pants":           "joggers",
    "trackpants":             "joggers",
    "track pants":            "joggers",
    "trouser track":          "joggers",
    "sweatpants":             "joggers",
    "sweat pants":            "joggers",
    "sweatshirt":             "sweatshirt",
    "sweatshirts":            "sweatshirt",
    "sweat shirt":            "sweatshirt",
    "leggings":               "leggings",
    "legging":                "leggings",
    "tights":                 "leggings",
    "jeggings":               "leggings",
    "night suit":             "nightwear",
    "night suits":            "nightwear",
    "nightsuit":              "nightwear",
    "nightwear":              "nightwear",
    "night wear":             "nightwear",
    "sleepwear":              "nightwear",
    "pajama set":             "nightwear",
    "pyjama set":             "nightwear",
    "pajamas":                "nightwear",
    "pyjamas":                "nightwear",
    "nighty":                 "nightwear",
    "nightie":                "nightwear",
    "nightdress":             "nightwear",
    "night dress":            "nightwear",
    "loungewear":             "nightwear",
    "lounge set":             "nightwear",

    # ── WOMEN — Eastern / Traditional ──
    "kurti":                  "kurti",
    "kurtis":                 "kurti",
    "ladies kurti":           "kurti",
    "women kurta":            "kurti",
    "lawn suit":              "lawn-suit",
    "lawn":                   "lawn-suit",
    "unstitched":             "unstitched",
    "unstitched suit":        "unstitched",
    "unstitched lawn":        "unstitched",
    "two piece suit ladies":  "ladies-two-piece",
    "ladies 2 piece":         "ladies-two-piece",
    "three piece lawn":       "ladies-three-piece",
    "3 piece suit ladies":    "ladies-three-piece",
    "ladies three piece":     "ladies-three-piece",
    "pret":                   "pret",
    "ready to wear":          "pret",
    "stitched":               "pret",
    "formal wear":            "ladies-formal",
    "party wear":             "ladies-formal",
    "luxury pret":            "ladies-formal",
    "bridal":                 "bridal",
    "bridal dress":           "bridal",
    "wedding dress":          "bridal",
    "lehenga":                "bridal",
    "peshwas":                "frock",
    "gharara":                "gharara",
    "sharara":                "sharara",
    "anarkali":               "anarkali",
    "frock":                  "frock",
    "maxi":                   "maxi-dress",
    "maxi dress":             "maxi-dress",
    "abaya":                  "abaya",
    "hijab":                  "hijab",
    "dupatta":                "dupatta",
    "shawl":                  "shawl",
    "stole":                  "shawl",
    "pashmina":               "shawl",
    "trouser suit":           "trouser-suit",
    "co-ord set":             "coord-set",
    "coord set":              "coord-set",
    "co-ord":                 "coord-set",
    "co-ords":                "coord-set",
    "co ord":                 "coord-set",
    "coord":                  "coord-set",
    "matching set":           "coord-set",

    # ── WOMEN — Western (24 Nov 2026: "crop tops" matched no category, so the profile's Eastern
    #    suits came back instead). Matched on whole words through CATEGORY_PATTERNS. ──
    "crop top":               "crop-top",
    "crop tops":              "crop-top",
    "croptop":                "crop-top",
    "croptops":               "crop-top",
    "crop-top":               "crop-top",
    "cropped top":            "crop-top",
    "cropped tops":           "crop-top",
    "crop tee":               "crop-top",
    "cropped tee":            "crop-top",
    "cropped t-shirt":        "crop-top",
    "tank top":               "tank-top",
    "tank tops":              "tank-top",
    "camisole":               "tank-top",
    "cami":                   "tank-top",
    "spaghetti top":          "tank-top",
    "tube top":               "tube-top",
    "tube tops":              "tube-top",
    "bandeau":                "tube-top",
    "halter top":             "halter-top",
    "halter tops":            "halter-top",
    "halter neck top":        "halter-top",
    "off shoulder top":       "off-shoulder-top",
    "off-shoulder top":       "off-shoulder-top",
    "off the shoulder top":   "off-shoulder-top",
    "off shoulder":           "off-shoulder-top",
    "off-shoulder":           "off-shoulder-top",
    "blouse":                 "blouse",
    "blouses":                "blouse",
    "bodysuit":               "bodysuit",
    "bodysuits":              "bodysuit",
    "body suit":              "bodysuit",
    "bra":                    "bra",
    "bras":                   "bra",
    "bralette":               "bra",
    "bralettes":              "bra",
    "sports bra":             "bra",
    "sports bras":            "bra",
    "underwear":              "underwear",
    "underpants":             "underwear",
    "panty":                  "underwear",
    "panties":                "underwear",
    "brief":                  "underwear",
    "briefs":                 "underwear",
    "boxers":                 "underwear",
    "boxer shorts":           "underwear",
    "lingerie":               "underwear",
    "intimates":              "underwear",
    "bikini":                 "swimwear",
    "bikinis":                "swimwear",
    "swimwear":               "swimwear",
    "swimsuit":               "swimwear",
    "swimsuits":              "swimwear",
    "bathing suit":           "swimwear",
    "bathing suits":          "swimwear",
    "swimming costume":       "swimwear",
    "swimming costumes":      "swimwear",
    "top":                    "womens-top",
    "tops":                   "womens-top",
    "western top":            "womens-top",
    "western tops":           "womens-top",
    "ladies top":             "womens-top",
    "ladies tops":            "womens-top",
    "skirt":                  "skirt",
    "skirts":                 "skirt",
    "mini skirt":             "skirt",
    "midi skirt":             "skirt",
    "maxi skirt":             "skirt",
    "western dress":          "western-dress",
    "western dresses":        "western-dress",
    "midi dress":             "western-dress",
    "mini dress":             "western-dress",
    "bodycon dress":          "western-dress",
    "slip dress":             "western-dress",
    "shirt dress":            "western-dress",
    "sundress":               "western-dress",
    "jumpsuit":               "jumpsuit",
    "jumpsuits":              "jumpsuit",
    "playsuit":               "jumpsuit",
    "romper":                 "jumpsuit",
    "saree":                  "saree",
    "sari":                   "saree",
    "palazzo":                "palazzo",
    "palazzo pants":          "palazzo",
    "culottes":               "palazzo",
    "dress pant":             "trouser",
    "dress pants":            "trouser",
    # Pakistani usage: a "dress" is often a suit
    "formal dress":           "ladies-formal",
    "formal dresses":         "ladies-formal",
    "pakistani formal":       "ladies-formal",
    "pakistani formal dress": "ladies-formal",
    "pakistani formal dresses": "ladies-formal",
    "party dress":            "ladies-formal",
    "pakistani dress":        "pret",
    "pakistani dresses":      "pret",
    "eastern dress":          "pret",
    "eastern dresses":        "pret",
    "desi dress":             "pret",
    "traditional dress":      "pret",

    # ── UNISEX / Accessories ──
    "khussa":                 "khussa",
    "chappal":                "chappal",
    "peshawari chappal":      "chappal",
    "sandal":                 "sandal",
    "loafer":                 "loafer",
    "sneaker":                "sneaker",
    "sneakers":               "sneaker",
    "perfume":                "perfume",
    "fragrance":              "perfume",
    "watch":                  "watch",
    "cap":                    "cap",
    "topi":                   "cap",
    "prayer cap":             "cap",
}
# fmt: on

# Reverse lookup: canonical category → set of acceptable product-title keywords
CATEGORY_KEYWORDS: dict[str, set[str]] = {
    "shalwar-kameez": {"shalwar", "salwar", "kameez", "qameez"},
    "kurta":          {"kurta", "kurta pajama", "kurta trouser", "kurta shalwar"},
    "kurta-pajama":   {"kurta", "pajama", "pajamas", "shalwar", "salwar", "trouser"},
    "casual-trouser-shirt": {"trouser", "shirt", "pant", "casual", "night suit", "nightwear", "t-shirt"},
    "waistcoat":      {"waistcoat", "vest", "kurta waistcoat"},
    "sherwani":       {"sherwani", "achkan", "groom"},
    "prince-coat":    {"prince coat", "achkan", "nehru", "bandhgala"},
    "two-piece-suit": {"pent coat", "pentcoat", "two piece", "2 piece", "2-piece", "blazer trouser", "blazer pant", "formal suit", "pent-coat", "coat pant", "coat trouser", "suit", "suits", "tuxedo", "tuxedos"},
    "three-piece-suit": {"three piece", "3 piece", "three-piece", "3-piece", "vest suit", "suit waistcoat", "coat pant waistcoat"},
    "blazer":         {"blazer", "sport coat", "sports coat"},
    "formal-shirt":   {"formal shirt", "dress shirt"},
    "casual-shirt":   {"casual shirt", "button down", "oxford", "button up"},
    "polo-shirt":     {"polo"},
    "t-shirt":        {"t-shirt", "t-shirts", "tee", "tee shirt", "tshirt", "tshirts", "t shirt", "drop shoulder"},
    "trouser":        {"trouser", "pant", "dress pant", "formal pant"},
    "chinos":         {"chino", "chinos"},
    "jeans":          {"jean", "jeans", "denim"},
    "jacket":         {"jacket", "bomber", "windbreaker"},
    "hoodie":         {"hoodie", "hoody"},
    "sweater":        {"sweater", "pullover", "cardigan", "knitwear"},
    "coat":           {"coat", "overcoat", "trench", "parka"},
    "shorts":         {"shorts", "short"},
    "kurti":          {"kurti", "kurtis", "women kurta", "ladies kurta"},
    "lawn-suit":      {"lawn", "lawn suit"},
    "unstitched":     {"unstitched", "fabric"},
    "ladies-two-piece":    {"two piece", "2 piece"},
    "ladies-three-piece":  {"three piece", "3 piece"},
    "pret":           {"pret", "ready to wear", "stitched", "rtw"},
    "ladies-formal":  {"formal", "party wear", "luxury pret", "evening"},
    "bridal":         {"bridal", "wedding", "bride", "dulhan", "lehenga"},
    "gharara":        {"gharara"},
    "sharara":        {"sharara"},
    "anarkali":       {"anarkali"},
    "frock":          {"frock"},
    "maxi-dress":     {"maxi", "maxi dress", "gown"},
    "abaya":          {"abaya"},
    "hijab":          {"hijab"},
    "dupatta":        {"dupatta", "chunri"},
    "shawl":          {"shawl", "pashmina", "stole"},
    "trouser-suit":   {"trouser suit", "pant suit"},
    "coord-set":      {"co-ord", "coord", "matching set"},
    "crop-top":       {"crop top", "cropped top", "cropped tee", "cropped t-shirt", "croptop"},
    "tank-top":       {"tank top", "camisole", "cami"},
    "tube-top":       {"tube top", "bandeau"},
    "halter-top":     {"halter"},
    "off-shoulder-top": {"off shoulder", "off-shoulder"},
    "blouse":         {"blouse"},
    "bodysuit":       {"bodysuit", "body suit"},
    "womens-top":     {"top", "tops", "blouse", "cami", "bodysuit"},
    "skirt":          {"skirt"},
    "western-dress":  {"dress"},
    "jumpsuit":       {"jumpsuit", "playsuit", "romper"},
    "saree":          {"saree", "sari"},
    "palazzo":        {"palazzo", "culotte"},
    "khussa":         {"khussa", "mojri"},
    "chappal":        {"chappal", "peshawari"},
    "sandal":         {"sandal"},
    "loafer":         {"loafer"},
    "sneaker":        {"sneaker"},
    "perfume":        {"perfume", "fragrance", "attar"},
    "watch":          {"watch"},
    "cap":            {"cap", "topi", "prayer cap"},
    "men-vest":       {"undershirt", "inner vest"},
    "bra":            {"bra", "bralette"},
    "underwear":      {"underwear", "underpants", "panty", "panties", "brief", "briefs",
                       "boxers", "lingerie", "intimates"},
    "swimwear":       {"swimwear", "swimsuit", "bikini", "bathing suit", "swimming costume"},
    "tracksuit":      {"tracksuit", "track suit", "jogging suit", "sweatsuit"},
    "joggers":        {"jogger", "trackpants", "track pants", "sweatpants", "sweat pants"},
    "sweatshirt":     {"sweatshirt", "sweat shirt"},
    "leggings":       {"legging", "tights", "jegging"},
    "nightwear":      {"night suit", "nightsuit", "nightwear", "sleepwear", "pajama set", "pyjama set", "nighty",
                       "nightie", "nightdress", "night dress", "loungewear", "lounge set"},
}

# Women's Western categories and the other new ones are matched on whole words, not substrings
# ("top" is in "laptop" and "topi", "dress" in "dress pant"), on the product's name, tags and
# category. A product must match its pattern; for the Western ones an Eastern set never counts.
_PIECE = r"(tops?|tees?|t-?shirts?|shirts?|polos?|tanks?|camis?|blouses?)"
CATEGORY_PATTERNS: dict[str, re.Pattern] = {
    "men-vest": re.compile(
        r"\b(?:men'?s?|mens|male)\b(?:(?!\b(?:suits?|waist\s?coats?)\b).){0,40}\bvests?\b(?!\s+suits?)|"
        r"\bvests?\s+for\s+men\b|\b(?:inner\s+vests?|undershirts?)\b"
    ),
    "bra": re.compile(r"\b(?:bras?|bralettes?)\b"),
    "underwear": re.compile(
        r"\b(?:underwear|underpants|pant(?:y|ies)|briefs?|boxers?|knickers|lingerie|intimates|thongs?)\b"
    ),
    "swimwear": re.compile(r"\b(?:swimwear|swimsuits?|bikinis?|bathing suits?|swimming costumes?)\b"),
    # 29 Nov 2026
    "tracksuit": re.compile(r"\b(?:track[- ]?suits?|jogging suits?|sweat[- ]?suits?)\b"),
    "joggers": re.compile(r"\b(?:joggers?|track[- ]?pants?|sweat[- ]?pants?|trouser track)\b"),
    "sweatshirt": re.compile(r"\bsweat[- ]?shirts?\b"),
    "leggings": re.compile(r"\b(?:leggings?|tights|jeggings?)\b"),
    # plain "pajamas" is left out: in Pakistan it is also the kurta's bottom ("Kurta Pajama")
    "nightwear": re.compile(r"\b(?:night[- ]?suits?|night[- ]?wear|sleep[- ]?wear|p[ay]jama sets?|night(?:y|ie)s?|"
                            r"night[- ]?dress(?:es)?|lounge[- ]?wear|lounge sets?|pj sets?)\b"),
    "crop-top": re.compile(rf"\bcrop(ped)?[- ]?{_PIECE}\b|\bcroptops?\b"),
    "tank-top": re.compile(r"\btank[- ]?tops?\b|\bcamisoles?\b|\bcamis?\b|\bspaghetti\b"),
    "tube-top": re.compile(r"\btube[- ]?tops?\b|\bbandeau\b"),
    "halter-top": re.compile(r"\bhalter\b(?!.*\b(dress(es)?|gowns?|jumpsuits?)\b)"),
    "off-shoulder-top": re.compile(r"\boff[- ](the[- ])?shoulders?\b(?!.*\b(dress(es)?|gowns?|jumpsuits?)\b)"),
    "blouse": re.compile(r"\bblouses?\b"),
    "bodysuit": re.compile(r"\bbody[- ]?suits?\b"),
    "womens-top": re.compile(rf"\btops?\b|\bblouses?\b|\bcamis?\b|\bbody[- ]?suits?\b|\bcrop(ped)?[- ]?{_PIECE}\b"
                             r"|\btank[- ]?tops?\b|\btube[- ]?tops?\b"),
    "skirt": re.compile(r"\bskirts?\b"),
    "western-dress": re.compile(r"(?<!night )(?<!night-)\bdress(es)?\b(?!\s*(pants?|trousers?|shirts?)\b)"),
    "jumpsuit": re.compile(r"\b(jump|play)[- ]?suits?\b|\brompers?\b"),
    "saree": re.compile(r"\bsarees?\b|\bsaris?\b"),
    "palazzo": re.compile(r"\bpalazzos?\b|\bculottes?\b"),
}
WESTERN_WOMEN_CATEGORIES = {"crop-top", "tank-top", "tube-top", "halter-top", "off-shoulder-top", "blouse",
                            "bodysuit", "womens-top", "skirt", "western-dress", "jumpsuit"}
# an Eastern outfit, whatever else its name says ("Saree & Crop Top", "Kurti Top", "3pc Shirt Trouser")
_EASTERN_PIECE = re.compile(
    r"\b(kameez|qameez|shalwar|salwar|kurtas?|kurtis?|unstitched|lawn|khaddar|karandi|dupattas?|lehe?ngas?|"
    r"ghararas?|shararas?|peshwas|anarkali|angrakha|chikan ?kari|sarees?|saris?|abayas?)\b"
    r"|\b[23] ?-?pcs?\b|\b(2|3|two|three)[- ]piece\b")
_EASTERN_DRESS = re.compile(r"\b(suits?|rtw|pret|ready to wear|stitched|formals?|luxury|embroidered|eid|festive|"
                           r"wedding|bridal|chiffon|organza|jamawar|velvet|shirt, trouser)\b")
# not clothing at all, though named "top" ("Top ProHD Filter Finish Loose Powder")
_NOT_CLOTHING = re.compile(r"\b(beauty|powder|foundation|lipsticks?|lip ?gloss|makeup|mascara|perfumes?|"
                           r"fragrances?|lotions?|serums?|creams?|nail|polish|bags?|wallets?|shoes?|heels|"
                           r"sandals?|sneakers?|caps?|hats?|socks)\b")
# what to offer instead when a category has nothing right now (never shown in its place)
CATEGORY_RELATED: dict[str, list[str]] = {
    "crop-top": ["tank tops", "t-shirts", "tops"],
    "tank-top": ["crop tops", "t-shirts", "tops"],
    "tube-top": ["crop tops", "halter tops", "tank tops"],
    "halter-top": ["tank tops", "crop tops", "tops"],
    "off-shoulder-top": ["tops", "blouses", "crop tops"],
    "blouse": ["tops", "shirts", "kurtis"],
    "bodysuit": ["tank tops", "tops", "crop tops"],
    "womens-top": ["t-shirts", "blouses", "kurtis"],
    "skirt": ["western dresses", "palazzo", "co-ord sets"],
    "western-dress": ["maxi dresses", "jumpsuits", "co-ord sets"],
    "jumpsuit": ["co-ord sets", "western dresses", "trouser suits"],
    "saree": ["lehenga", "party wear", "formal wear"],
    "palazzo": ["trousers", "co-ord sets", "jeans"],
    "gharara": ["sharara", "lehenga", "party wear"],
    "sharara": ["gharara", "palazzo", "party wear"],
    "tracksuit": ["joggers", "hoodies", "sweatshirts"],
    "joggers": ["trousers", "shorts", "tracksuits"],
    "sweatshirt": ["hoodies", "sweaters", "t-shirts"],
    "leggings": ["palazzo", "trousers", "joggers"],
    "nightwear": ["co-ord sets", "t-shirts", "shorts"],
}


# fabric or range words: a "Lawn Kurti" is a kurti, a "Pret Kameez Shalwar" a shalwar kameez
_FABRIC_OR_RANGE = {"lawn-suit", "unstitched", "pret", "ladies-formal", "womens-top", "western-dress", "blouse"}


def _garment_type(text: str) -> str | None:
    """The garment a name states: the first named garment, a fabric or range word only when it's
    the only one."""
    normalized = text.lower()
    found: list[tuple[int, int, str]] = []
    for phrase in _MULTI_WORD_GARMENTS:
        m = re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", normalized)
        if m and not (phrase in ("top", "tops") and _NOT_A_TOP.match(normalized[m.end():])):
            found.append((m.start(), -len(phrase), CATEGORY_MAP[phrase]))
    found.sort()
    specific = [c for _, _, c in found if c not in _FABRIC_OR_RANGE]
    if specific:
        return specific[0]
    generic = [c for _, _, c in found if c not in ("womens-top", "western-dress", "blouse")]
    return generic[0] if generic else None


def related_categories(category: str | None) -> list[str]:
    """Closest categories to offer when `category` has nothing right now."""
    return CATEGORY_RELATED.get(category or "", [])


def subcategory_of(title: str, category: str | None = None, tags: list[str] | None = None) -> str | None:
    """The product's own garment type (canonical key), from its name first, then its store category:
    "crop-top", "gharara", "kurti" ... None when nothing names one. Western pieces in an Eastern set
    ("Saree & Crop Top") are the set, not the piece."""
    text = f"{title} {category or ''} {' '.join(tags or [])}".lower()
    if _NOT_CLOTHING.search(title.lower()):
        return None
    for key in ("men-vest", "bra", "underwear", "swimwear", "nightwear", "tracksuit"):
        if CATEGORY_PATTERNS[key].search(text):
            return key
    for key in ("crop-top", "tube-top", "halter-top", "off-shoulder-top", "bodysuit", "tank-top", "jumpsuit",
                "saree", "palazzo", "skirt", "joggers", "sweatshirt", "leggings"):
        if CATEGORY_PATTERNS[key].search(title.lower()) and (key in ("saree", "palazzo")
                                                              or not _EASTERN_PIECE.search(text)):
            return key
    for source in (title, category or ""):
        found = _garment_type(source)
        if found:
            return found
    if not _EASTERN_PIECE.search(text):
        for key in ("blouse", "western-dress", "womens-top"):
            if CATEGORY_PATTERNS[key].search(title.lower()):
                return key
    return None


ADULT_ONLY_CATEGORIES = frozenset({"bra", "underwear"})


def requires_adult_access(category: str | None) -> bool:
    """Whether a requested garment is restricted to adult recommendations."""
    return category in ADULT_ONLY_CATEGORIES


def is_adult_only_product(title: str, category: str | None = None, tags: list[str] | None = None) -> bool:
    """True for bras and underwear; swimwear is intentionally not in this policy."""
    return requires_adult_access(subcategory_of(title, category, tags))


# Categories that should NEVER co-appear in results.
# When user asks for category X, products matching any category in set Y are BLOCKED.
CATEGORY_CONFLICTS: dict[str, set[str]] = {
    # Eastern ↔ Western conflicts
    "two-piece-suit": {"shalwar-kameez", "kurta", "kurti", "t-shirt", "casual-shirt", "hoodie", "waistcoat", "sherwani", "kurta-pajama"},
    "three-piece-suit": {"shalwar-kameez", "kurta", "kurti", "t-shirt", "casual-shirt", "hoodie", "kurta-pajama"},
    "shalwar-kameez": {"two-piece-suit", "three-piece-suit", "blazer", "jeans", "t-shirt", "chinos", "casual-trouser-shirt"},
    "kurta":          {"two-piece-suit", "three-piece-suit", "blazer", "jeans", "t-shirt", "chinos", "hoodie", "casual-trouser-shirt"},
    "kurti":          {"two-piece-suit", "blazer", "jeans", "shalwar-kameez"},
    "blazer":         {"shalwar-kameez", "kurta", "kurti", "hoodie", "t-shirt"},
    "sherwani":       {"casual-shirt", "t-shirt", "jeans", "blazer", "hoodie", "two-piece-suit"},
    "prince-coat":    {"casual-shirt", "t-shirt", "jeans", "hoodie", "two-piece-suit"},
    # Western standalone items — block eastern sets
    "trouser":        {"kurta", "shalwar-kameez", "waistcoat", "sherwani", "kurti"},
    "chinos":         {"kurta", "shalwar-kameez", "waistcoat", "sherwani", "kurti"},
    "jeans":          {"kurta", "shalwar-kameez", "waistcoat", "sherwani", "kurti"},
    "t-shirt":        {"kurta", "shalwar-kameez", "formal-shirt", "sherwani", "kurti"},
    "casual-shirt":   {"kurta", "shalwar-kameez", "sherwani", "kurti", "waistcoat"},
    "polo-shirt":     {"kurta", "shalwar-kameez", "sherwani"},
    "jacket":         {"kurta", "shalwar-kameez", "sherwani"},
    "hoodie":         {"kurta", "shalwar-kameez", "sherwani", "blazer", "two-piece-suit"},
    "sweater":        {"kurta", "shalwar-kameez", "sherwani"},
    "shorts":         {"kurta", "shalwar-kameez", "sherwani", "trouser"},
    # Accessories shouldn't mix with clothing
    "waistcoat":      {"jeans", "t-shirt", "hoodie", "shorts", "two-piece-suit", "three-piece-suit", "blazer"},
}


# ── Occasion → default garments ──
EVENT_GARMENTS: dict[str, list[str]] = {
    "mehndi":   ["embroidered kurta", "waistcoat", "shalwar kameez"],
    "mayun":    ["yellow kurta", "shalwar kameez"],
    "nikah":    ["white kurta", "waistcoat", "sherwani"],
    "baraat":   ["sherwani", "prince coat", "two-piece-suit", "pent coat",],
    "walima":   ["suit", "blazer", "waistcoat", "formal"],
    "wedding":  ["sherwani", "waistcoat", "suit", "prince coat"],
    "eid":      ["kurta", "shalwar kameez", "waistcoat"],
    "office":   ["formal shirt", "trouser", "blazer"],
    "casual":   ["t-shirt", "jeans", "casual shirt"],
    "party":    ["blazer", "formal shirt", "suit"],
    "date":     ["casual shirt", "chinos", "blazer"],
    "friday":   ["kurta", "shalwar kameez"],
    "funeral":  ["white shalwar kameez", "white kurta"],
    "interview": ["suit", "formal shirt", "blazer"],
}

COLOR_KEYWORDS = {
    "black", "white", "navy", "blue", "red", "green", "beige", "cream",
    "brown", "maroon", "pink", "purple", "grey", "gray", "olive", "mustard",
    "teal", "gold", "silver", "peach", "coral", "burgundy", "emerald",
    "charcoal", "sky blue", "royal blue", "off white", "ivory", "rust",
    "lavender", "mint", "sage", "plum", "copper", "bronze", "turquoise",
    "magenta", "yellow", "orange", "khaki", "tan", "wine", "pastel",
}

# ── Ethnicity → cultural outfit keywords ──
# The culture's own pieces, plus (21 Nov 2026) the words that find its real products in
# our catalog (shared/culture_styles.py): the old lists matched almost nothing we sell.
ETHNICITY_KEYWORDS: dict[str, set[str]] = {
    "punjabi": {"phulkari", "punjabi jutti", "patiala", "paranda", "phulkari dupatta"},
    "sindhi": {"ajrak", "sindhi cap", "sindhi topi", "mirror work", "sheesha", "ralli"},
    "balochi": {"balochi", "balochi dress", "balochi embroidery", "mirror work", "balochi chappal"},
    "pathan": {"pathani", "peshawari chappal", "pakol", "chitrali", "peshawari"},
    "saraiki": {"chunri", "bandhani", "saraiki", "multani"},
    "gilgiti": {"choga", "khoi", "hunza", "gilgit"},
    "kashmiri": {"pheran", "phiran", "kashmiri", "pashmina", "tilla"},
    "hazarewal": {"makhmal", "hazara"},
}
for _key in ETHNICITY_KEYWORDS:
    ETHNICITY_KEYWORDS[_key] |= culture_words(_key)

# Multi-word garment phrases to detect before splitting into tokens
_MULTI_WORD_GARMENTS = sorted(CATEGORY_MAP.keys(), key=len, reverse=True)

def _domain_alias(base_url: str) -> set[str]:
    """The site name from the address ("ricimelion"), skipping country/shop
    prefixes: "pk.sapphireonline.pk" must not make every "pk" mean Sapphire."""
    labels = base_url.replace("https://", "").replace("http://", "").split(".")
    label = next((x for x in labels if x not in {"www", "pk", "shop", "store"}), "")
    return {label.lower()} if len(label) >= 4 else set()


BRAND_ALIASES: dict[str, set[str]] = {
    brand.name: {brand.name.lower(), *_domain_alias(brand.base_url)} for brand in PAKISTANI_BRANDS
}
# Every catalog brand by its display name and key ("maryum n maria"), so a chat
# request like "show me Lulusar" filters to it.
for _feed_brand in FEED_BRANDS:
    BRAND_ALIASES.setdefault(_feed_brand.name, set()).update(
        {_feed_brand.name.lower(), _feed_brand.key.replace("-", " ")})
BRAND_ALIASES.update(
    {
        "Junaid Jamshed": {"junaid jamshed", "j.", "j ", "junaid", "jj"},
        "Ideas (Gul Ahmed)": {"ideas", "gul ahmed", "gulahmed"},
        "Maria.B": {"maria b", "maria.b", "mariab"},
        "Bonanza Satrangi": {"bonanza", "satrangi", "bonanza satrangi"},
        # 29 Nov 2026 stores: "bandana" is also a headscarf, so only the store's own name counts
        "Bandana": {"bandana.pk", "bandana pk", "bandana store", "bandana brand"},
        "MTJ (Tariq Jamil)": {"mtj", "tariq jamil"},
        "Darc Zila": {"darc zila", "darczila"},
    }
)


def build_search_context(
    profile: UserProfileInput,
    user_message: str,
    assistant_message: str,
    chat_context: str,
    dynamic_prefs: dict | None = None,
) -> dict:
    """Build a search context dict from profile + chat messages."""
    dynamic_prefs = dynamic_prefs or {}
    dynamic_colors_provided = "colors" in dynamic_prefs
    dynamic_text = _dynamic_prefs_text(dynamic_prefs)
    current_request_text = " ".join(
        filter(
            None,
            [
                user_message,
                dynamic_text,
                assistant_message,
            ],
        )
    ).lower()
    chat_combined = " ".join(
        filter(
            None,
            [
                user_message,
                assistant_message,
                chat_context,
            ],
        )
    ).lower()
    profile_combined = " ".join(
        filter(
            None,
            [
                " ".join(profile.style_preferences),
                " ".join(profile.preferred_colors),
                " ".join(profile.occasions),
                profile.skin_tone or "",
                profile.body_type or "",
            ],
        )
    ).lower()
    combined = f"{chat_combined} {profile_combined}".strip()
    requested_brands = _extract_brands(current_request_text)
    construction = _extract_construction(current_request_text)

    # ── Detect garment with strict priority ─────────────────────────────
    # The current user message is the source of truth.  Older chat context,
    # profile defaults, or a bad AI trigger must not override "pent coat" with
    # "shalwar kameez" (or the reverse).
    exact_category: str | None = None
    detected_garment: str | None = None
    # the garment the user named in this message wins over the stylist's trigger (24 Nov 2026: "suggest
    # me some croptop" came back as shalwar kameez); the trigger fills in when the message names none
    detected = _detect_garment(user_message or "")
    if detected:
        detected_garment, exact_category = detected
    dynamic_garment = str(dynamic_prefs.get("garment") or "").strip()
    if dynamic_garment and not exact_category:
        detected = _detect_garment(dynamic_garment)
        if detected:
            detected_garment, exact_category = detected

    for source_text in (user_message, dynamic_text, assistant_message, chat_context, profile_combined):
        if exact_category:
            break
        detected = _detect_garment(source_text)
        if detected:
            detected_garment, exact_category = detected
            break

    outfit_context = _extract_outfit_context(current_request_text, exact_category)
    if not outfit_context:
        outfit_context = _extract_outfit_context(chat_combined, exact_category)
    if outfit_context == "shalwar-kameez-waistcoat":
        exact_category = "waistcoat"
        detected_garment = "waistcoat for shalwar kameez"

    # ── Also tolerate canonical category keys (e.g. "two-piece-suit") that
    # may be emitted by the AI or other producers. Accept both hyphenated and
    # space-separated forms to be more robust.
    if not exact_category:
        for source_text in (user_message, dynamic_text, assistant_message, chat_context, profile_combined):
            normalized_source = source_text.lower()
            for canonical in set(CATEGORY_MAP.values()):
                if (
                    canonical not in normalized_source
                    and canonical.replace("-", " ") not in normalized_source
                ):
                    continue
                exact_category = canonical
                # present a human-friendly detected_garment where possible
                detected_garment = canonical.replace("-", " ")
                break
            if exact_category:
                break

    # ── Tokenize remaining text ──
    tokens = set(re.findall(r"[a-z][a-z-]{2,}", combined))

    # ── Colors ──
    # Colors directly mentioned in chat are hard requirements for this search.
    # Profile colors remain soft preferences only.
    requested_colors = _normalize_dynamic_colors(dynamic_prefs.get("colors"))
    for color in _extract_colors(current_request_text):
        if color not in requested_colors:
            requested_colors.append(color)
    colors: list[str] = requested_colors[:]
    # Only what the user chose: the skin-tone labels "Olive" and "Brown" are
    # colour words too, and must never become a clothing-colour preference.
    profile_colour_text = " ".join(
        [" ".join(profile.style_preferences), " ".join(profile.preferred_colors), " ".join(profile.occasions)]
    ).lower()
    for c in _extract_colors(profile_colour_text):
        if c not in colors:
            colors.append(c)
    for c in profile.preferred_colors:
        normalized = c.lower().strip()
        if normalized and normalized not in colors:
            colors.append(normalized)

    # ── Gender ──
    gender = normalize_gender(profile.gender)

    # ── Build search query ──
    if detected_garment:
        query_parts = [detected_garment]
    else:
        # Fallback: look for single-word garments in tokens
        # never a bare "top"/"cami" from old chat or the profile ("top picks" is not a garment)
        single_word_garments = {k for k in CATEGORY_MAP if " " not in k} - {"top", "tops", "cami", "coord"}
        found = sorted(tokens & single_word_garments)
        if found:
            best = found[0]
            exact_category = CATEGORY_MAP[best]
            detected_garment = best
            query_parts = [best]
        else:
            query_parts = _default_garments(gender, profile)

    # Prepend color to query
    query_colors = requested_colors if dynamic_colors_provided else (requested_colors or colors)
    if query_colors:
        query_parts = [f"{query_colors[0]} {query_parts[0]}"] + query_parts[1:]

    search_query = " ".join(query_parts[:3]).strip()

    # ── Budget ──
    invalid_budget = _contains_negative_budget(current_request_text)
    budget_min = _positive_int_or_none(dynamic_prefs.get("budget_min"))
    budget_max = _positive_int_or_none(dynamic_prefs.get("budget_max"))
    if dynamic_prefs.get("budget_min") is not None and budget_min is None:
        invalid_budget = True
    if dynamic_prefs.get("budget_max") is not None and budget_max is None:
        invalid_budget = True
    # Only the USER's words can set a budget: the stylist's replies quote product
    # prices ("this one is PKR 232,000"), which must never become the budget.
    if budget_min is None and budget_max is None:
        budget_min, budget_max = _extract_budget(f"{user_message} {dynamic_text}")
    if budget_min is None and budget_max is None:
        # each of the user's earlier lines on its own, newest first ("10000" answering "Budget kitna hai?")
        for line in reversed(_user_lines(chat_context)):
            budget_min, budget_max = _extract_budget(line)
            if budget_min is not None or budget_max is not None:
                break
    # the user's own words first: the stylist's search note can still carry an older size (2 Dec 2026: "3XL"
    # in the chat kept bringing XL products)
    requested_size = (
        _extract_size(user_message)
        or _extract_size(str(dynamic_prefs.get("size") or ""))
        or _extract_size(current_request_text)
        or _extract_size(chat_combined)
    )

    return {
        "search_query": search_query,
        "exact_category": exact_category,
        "detected_garment": detected_garment,
        "gender": gender,
        "colors": colors,
        "requested_colors": requested_colors,
        "combined_text": combined,
        # Budget asked for in this chat: a hard limit (spec §7.3, SRDS SFR-023).
        "budget_min": budget_min,
        "budget_max": budget_max,
        # The onboarding budget is a preference, not a wall: it only ranks
        # (otherwise a low profile budget hides whole categories, e.g. hoodies).
        "profile_budget_min": profile.budget_min,
        "profile_budget_max": profile.budget_max,
        "requested_size": requested_size,
        "invalid_budget": invalid_budget,
        "requested_brands": requested_brands,
        "construction": construction,
        "outfit_context": outfit_context,
        "ethnicity": (profile.ethnicity or "").lower().strip() if hasattr(profile, 'ethnicity') else "",
        # a cut asked for in the shopper's own words (slim, oversized, wide leg ...)
        "fit": detect_fit(f"{user_message} {dynamic_text}"),
    }


def _default_garments(gender: str, profile: UserProfileInput) -> list[str]:
    styles = [s.lower() for s in profile.style_preferences]
    if any(s in styles for s in ("ethnic", "formal", "classic")):
        return ["kurta"] if gender == "male" else ["kurti"]
    if any(s in styles for s in ("streetwear", "casual")):
        return ["jeans", "shirt"] if gender == "male" else ["jeans", "top"]
    if gender == "male":
        return ["casual shirt"]
    return ["kurti"]


def _dynamic_prefs_text(dynamic_prefs: dict) -> str:
    parts: list[str] = []
    garment = dynamic_prefs.get("garment")
    if garment:
        parts.append(str(garment))
    colors = _normalize_dynamic_colors(dynamic_prefs.get("colors"))
    if colors:
        parts.append(" ".join(colors))
    occasion = dynamic_prefs.get("occasion")
    if occasion:
        parts.append(str(occasion))
    notes = dynamic_prefs.get("style_notes")
    if notes:
        parts.append(str(notes))
    return " ".join(parts).lower()


def _normalize_dynamic_colors(raw: object) -> list[str]:
    if not raw:
        return []
    values = raw if isinstance(raw, list) else [raw]
    colors: list[str] = []
    for value in values:
        color = str(value).lower().strip()
        if color and color not in colors:
            colors.append(color)
    return colors


def _positive_int_or_none(value: object) -> int | None:
    if value is None:
        return None
    try:
        parsed = int(str(value).replace(",", "").strip())
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


_NOT_A_TOP = re.compile(r"\s*(\d|ten\b|five\b|three\b|picks?\b|brands?\b|rated\b|selling\b|sellers?\b|quality\b|"
                       r"notch\b|class\b|choices?\b|trending\b|of\b|stores?\b|deals?\b|products?\b|items?\b|"
                       r"designers?\b|suggestions?\b|options?\b|kurt|kameez|suits?\b|shalwar)")


def _detect_garment(text: str) -> tuple[str, str] | None:
    """Return (detected phrase, canonical category) from text.

    We choose the earliest explicit phrase in the source text, with longer
    phrases winning only when they start at the same position. This preserves
    the user's current wording and avoids old/default context overriding it.
    """
    normalized = text.lower()
    matches: list[tuple[int, int, str, str]] = []
    for phrase in _MULTI_WORD_GARMENTS:
        pattern = rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"
        for match in re.finditer(pattern, normalized):
            if phrase in ("top", "tops") and _NOT_A_TOP.match(normalized[match.end():]):
                continue  # "top 5 kurtis", "top picks", "top quality": not the garment
            matches.append((match.start(), -len(phrase), phrase, CATEGORY_MAP[phrase]))
            break
    if not matches:
        return None
    _, _, phrase, category = sorted(matches)[0]
    return phrase, category


_AMOUNT = r"(\d[\d,]*(?:\.\d+)?)\s*(?:(k|thousand|hazaa?r|hazar|lakhs?|lacs?)(?![a-z]))?"
_MONEY_BEFORE = r"(?:rs\.?|pkr|rupees?|budget(?:\s+(?:is|of|hai|ka|tak))?|under|below|upto|up\s+to|max(?:imum)?|within|less\s+than|around|about|tak)"
_MONEY_AFTER = r"(?:pkr|rs\.?|rupees?|ka\s+budget|budget|tak|ke\s+andar|se\s+kam|max)"
_NOT_MONEY_AFTER = re.compile(r"^\s*(?:cm|kg|kgs|inch|inches|in\b|\"|ft|feet|years?|yrs?|y/o|pc|pcs|piece|%|meters?|m\b)")
_UPPER_WORDS = re.compile(r"\b(under|below|upto|up to|max|maximum|within|less than|budget|tak|ke andar|se kam)\b")
_RANGE = re.compile(rf"{_AMOUNT}\s*(?:-|–|to|se|and)\s*{_AMOUNT}")


def _to_rupees(number: str, unit: str | None) -> int | None:
    try:
        value = float(number.replace(",", ""))
    except ValueError:
        return None
    unit = (unit or "").lower()
    if unit in ("k", "thousand", "hazar", "hazaar", "hazr"):
        value *= 1_000
    elif unit in ("lakh", "lac", "lakhs", "lacs"):
        value *= 100_000
    return int(round(value)) if value > 0 else None


def _user_lines(chat_context: str) -> list[str]:
    """The user's own lines of a "User: ... / Stylist: ..." transcript, oldest first
    (plain text without speakers counts as the user's)."""
    lines = [ln for ln in (chat_context or "").splitlines() if ln.strip()]
    if not any(re.match(r"\s*(user|stylist|assistant|zayn)\s*:", ln, re.I) for ln in lines):
        return lines
    return [re.sub(r"^\s*user\s*:\s*", "", ln, flags=re.I) for ln in lines if re.match(r"\s*user\s*:", ln, re.I)]


def _extract_budget(text: str) -> tuple[int | None, int | None]:
    """(min, max) PKR from what the user wrote; (None, None) when no budget.

    A number only counts as money with a money word or unit next to it
    ("Rs 5000", "10000pkr", "under 8,000", "10k", "2 lakh", "budget is 9000")
    or a k/hazar/lakh suffix; sizes and measurements ("175 cm", "size 32",
    "3pc", "2026") are never a budget. "5k-10k" / "between 5000 and 10000"
    is a range. Fixed 18 Nov 2026: "10k" was missed and any 3-digit number,
    or the largest price anywhere in the chat, could become the budget."""
    text = text.lower()
    bare = re.fullmatch(r"\s*(\d[\d,]*)\s*", text)
    if bare:  # the whole answer is a number, e.g. to "Budget kitna hai?": a budget from PKR 500 up
        value = _to_rupees(bare.group(1), None)
        return (None, value) if value and value >= 500 else (None, None)
    rng = _RANGE.search(text)
    if rng:
        lo, hi = _to_rupees(rng.group(1), rng.group(2) or rng.group(4)), _to_rupees(rng.group(3), rng.group(4))
        before = text[max(0, rng.start() - 25):rng.start()]
        is_money = (rng.group(2) or rng.group(4) or re.search(rf"{_MONEY_BEFORE}|between", before)
                    or re.match(rf"\s*{_MONEY_AFTER}", text[rng.end():]))
        if lo and hi and is_money and not _NOT_MONEY_AFTER.match(text[rng.end():]) and hi >= 500:
            return (min(lo, hi), max(lo, hi))
    amounts: list[int] = []
    for m in re.finditer(_AMOUNT, text):
        after, unit = text[m.end():], m.group(2)
        if _NOT_MONEY_AFTER.match(after) and not unit:
            continue
        before = text[max(0, m.start() - 25):m.start()]
        money = bool(unit) or re.search(rf"{_MONEY_BEFORE}\s*$", before) or re.match(rf"\s*{_MONEY_AFTER}\b", after)
        if not money:
            continue
        value = _to_rupees(m.group(1), unit)
        if value and value >= 100:  # a PKR budget below 100 isn't a clothing budget
            amounts.append(value)
    if not amounts:
        return None, None
    if _UPPER_WORDS.search(text) or len(amounts) == 1:
        return None, amounts[-1]  # the latest amount the user named
    return min(amounts), max(amounts)


def _contains_negative_budget(text: str) -> bool:
    return bool(
        re.search(
            r"(?<!\d)-\s*\d[\d,]*\s*(?:pkr|rs\.?|rupees?)?\b",
            text,
            flags=re.IGNORECASE,
        )
    )


def _extract_colors(text: str) -> list[str]:
    """Extract color words/phrases while preserving user-message priority."""
    normalized = text.lower()
    colors: list[str] = []
    for color in sorted(COLOR_KEYWORDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(color)}\b", normalized) and color not in colors:
            colors.append(color)
    return colors


def _extract_brands(text: str) -> list[str]:
    normalized = f" {text.lower()} "
    found: list[str] = []
    for brand, aliases in BRAND_ALIASES.items():
        for alias in aliases:
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", normalized):
                found.append(brand)
                break
    return found


# ── Cuts / fits (21 Nov 2026, the app's fit guide) ─────────────────────────────
# fit -> (what a shopper says, what product names say). A fit is only ever read from the
# shopper's own words; product names that state a cut are matched on whole words.
FIT_TERMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "oversized": (
        ("oversized", "over-sized", "over sized", "oversize", "boxy", "drop shoulder", "drop-shoulder"),
        ("oversized", "over-sized", "over sized", "oversize", "boxy", "drop shoulder", "drop-shoulder"),
    ),
    "wide": (
        ("wide leg", "wide-leg", "wide fit", "baggy", "palazzo"),
        ("wide leg", "wide-leg", "wide fit", "baggy", "palazzo", "loose fit", "relaxed fit", "flared", "flare",
         "bootcut", "boot cut", "culotte", "culottes"),
    ),
    "slim": (
        ("slim fit", "slim-fit", "skinny", "muscle fit"),
        ("slim fit", "slim-fit", "slim", "skinny", "muscle fit", "super slim", "fitted"),
    ),
    "straight": (
        ("straight fit", "straight leg", "straight-leg", "straight cut"),
        ("straight fit", "straight leg", "straight-leg", "straight cut", "straight"),
    ),
    "regular": (
        ("regular fit", "regular-fit", "classic fit", "standard fit"),
        ("regular fit", "regular-fit", "classic fit", "standard fit", "regular"),
    ),
}
# Product words that mean the opposite cut (someone asking for wide-leg never wants skinny).
FIT_CONFLICTS: dict[str, tuple[str, ...]] = {
    "slim": ("oversized", "oversize", "boxy", "drop shoulder", "drop-shoulder", "wide leg", "wide-leg", "baggy",
             "palazzo", "loose fit", "relaxed fit"),
    "oversized": ("slim fit", "slim-fit", "skinny", "muscle fit", "fitted", "super slim"),
    "wide": ("slim fit", "slim-fit", "skinny", "super slim"),
    "straight": ("skinny", "wide leg", "wide-leg", "baggy", "palazzo", "flared", "bootcut", "boot cut"),
    "regular": ("oversized", "oversize", "boxy", "drop shoulder", "drop-shoulder", "skinny", "slim fit",
                "slim-fit", "muscle fit"),
}
FIT_LABELS = {"slim": "slim-fit", "oversized": "oversized", "wide": "wide-leg", "straight": "straight-fit",
              "regular": "regular-fit"}
_BOTTOM_WORD = r"(jeans|denims?|trousers?|pants?|chinos?)"


def _has_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", text) is not None


def detect_fit(text: str) -> str | None:
    """The cut a shopper asked for ("oversized t-shirt", "wide leg jeans", "slim jeans"), or None."""
    t = (text or "").lower()
    for fit, (says, _) in FIT_TERMS.items():
        if any(_has_phrase(t, p) for p in says):
            return fit
    # short forms that only mean a cut in front of a bottom: "straight jeans", "slim trousers"
    for fit, word in (("straight", "straight"), ("slim", "slim"), ("wide", "wide")):
        if re.search(rf"\b{word}\s+{_BOTTOM_WORD}\b", t):
            return fit
    return None


def fit_match(product_text: str, fit: str) -> int:
    """1: the product's name/tags say this cut; -1: they say the opposite cut; 0: they don't say."""
    t = (product_text or "").lower()
    if any(_has_phrase(t, p) for p in FIT_TERMS[fit][1]):
        return 1
    if any(_has_phrase(t, p) for p in FIT_CONFLICTS.get(fit, ())):
        return -1
    return 0


def _extract_construction(text: str) -> str | None:
    normalized = text.lower()
    if re.search(r"\bunstitched\b|\bfabric\b|\bcloth only\b", normalized):
        return "unstitched"
    if re.search(r"\bstitched\b|\bready to wear\b|\bready-to-wear\b|\bpret\b|\brtw\b", normalized):
        return "stitched"
    return None


def _extract_outfit_context(text: str, exact_category: str | None) -> str | None:
    normalized = text.lower()
    has_waistcoat = "waistcoat" in normalized or "waist coat" in normalized
    has_shalwar = any(
        phrase in normalized
        for phrase in ("shalwar kameez", "shalwar qameez", "salwar kameez", "kurta shalwar")
    )
    if has_waistcoat and has_shalwar:
        return "shalwar-kameez-waistcoat"
    if exact_category == "three-piece-suit":
        return "western-three-piece"
    return None


_SIZE_WORDS = (  # biggest first, whole words: "3xl" / "3 XL" is never read as "XL" (2 Dec 2026, the user's report)
    ("4XL", re.compile(r"\b(?:4\s*xl|xxxxl|4\s*x\s*l)\b")),
    ("XXXL", re.compile(r"\b(?:3\s*xl|xxxl|triple\s*xl|3\s*x\s*l)\b")),
    ("XXL", re.compile(r"\b(?:2\s*xl|xxl|double\s*xl|xx[\s-]*large|2\s*x\s*l)\b")),
    ("XL", re.compile(r"\b(?:xl|x[\s-]*large|extra[\s-]*large)\b")),
    ("XS", re.compile(r"\b(?:xs|x[\s-]*small|extra[\s-]*small)\b")),
    ("L", re.compile(r"\b(?:large|size\s*l|l\s*size)\b|(?<![\w/])l(?![\w/])")),
    ("M", re.compile(r"\b(?:medium|size\s*m|m\s*size)\b|(?<![\w/])m(?![\w/])")),
    ("S", re.compile(r"\b(?:small|size\s*s|s\s*size)\b|(?<![\w/'])s(?![\w/'])")),
)


def _extract_size(text: str) -> str | None:
    normalized = (text or "").lower()
    for size, rx in _SIZE_WORDS:
        if rx.search(normalized):
            return size
    return None


def product_matches_category(
    title: str,
    tags: list[str],
    product_category: str | None,
    exact_category: str | None,
) -> bool:
    """Check if a product matches the user's requested exact category.

    Returns True if no category filter is active, or if the product's
    title/tags/category contain keywords for the requested category.
    """
    if not exact_category:
        return True

    # ── Strict Shalwar Kameez Suit Filter (No standalone bottoms/tops allowed) ──
    if exact_category == "shalwar-kameez":
        title_lower = title.lower()
        blob_lower = f"{title_lower} {' '.join(tags).lower()} {product_category or ''}".lower()
        if re.search(
            r"shalwar[ -]?kameez|shalwar[ -]?qameez|salwar[ -]?kameez|salwar[ -]?qameez",
            blob_lower,
        ):
            return True

        # Clean the blob to remove category compound names (space or hyphen)
        clean_blob = re.sub(
            r"shalwar[ -]?kameez|shalwar[ -]?qameez|salwar[ -]?kameez|salwar[ -]?qameez",
            "",
            blob_lower,
        )
        clean_blob = re.sub(r"\s+", " ", clean_blob)

        has_bottom = any(
            w in clean_blob for w in ["shalwar", "salwar", "pajama", "pajamas", "trouser", "bottom"]
        )
        has_top = any(w in clean_blob for w in ["kameez", "qameez", "kurta", "kurti", "top"])
        has_suit_keyword = any(w in clean_blob for w in ["suit", "set", "2pc", "3pc", "2 piece", "3 piece", "2-piece", "3-piece", "pair"])
        
        is_suit = has_suit_keyword or (has_bottom and has_top)
        if not is_suit:
            return False

    pattern = CATEGORY_PATTERNS.get(exact_category)
    if pattern is not None:  # whole words on the name, tags and store category
        name = title.lower()
        if _NOT_CLOTHING.search(name):
            return False
        if pattern.search(name):
            return True
        # the store's category only counts when the name itself states no other garment
        # ("Paneled Collar Dress" filed under jumpsuits is a dress)
        if any(p.search(name) for k, p in CATEGORY_PATTERNS.items() if k != exact_category):
            return False
        if exact_category == "western-dress":  # Eastern stores file coded suits ("KIWI", "HB-404") as "dress"
            return False
        return bool(pattern.search(f"{' '.join(tags)} {product_category or ''}".lower()))

    acceptable = CATEGORY_KEYWORDS.get(exact_category)
    if not acceptable:
        return True  # unknown category, don't filter

    blob = f"{title} {' '.join(tags)} {product_category or ''}".lower()
    if exact_category == "t-shirt":
        title_l = title.lower()
        # a drop-shoulder hoodie, a knit shrug or a tee-and-shorts set is not a t-shirt,
        # whatever the catalog category says
        if re.search(r"\b(hoodies?|sweat[ -]?shirts?|sweaters?|jackets?|cardigans?|jumpers?|shrugs?|shorts?)\b", title_l):
            return False
        # a button-down "Classic Fit Shirt" isn't either: a shirt counts only as a t-shirt or tee
        if re.search(r"\bshirts?\b", title_l) and not re.search(r"\bt[- ]?shirts?\b|\btees?\b", title_l):
            return False
        # "sweatshirt" contains "tshirt": without this every sweatshirt counted as a t-shirt
        blob = re.sub(r"sweat[ -]?shirts?", " ", blob)

    # Positive: product must contain at least one keyword for this category
    if any(kw in blob for kw in acceptable):
        return True

    # Negative: reject if product clearly belongs to a conflicting category
    return False


_BOTTOM_CATEGORIES = {"jeans", "trouser", "chinos", "shorts", "joggers", "leggings"}
_TOP_IN_TITLE = re.compile(
    r"\b(shirts?|t-?shirts?|tees?|tops?|sweaters?|sweatshirts?|hoodies?|jackets?|blazers?|cardigans?|"
    r"pullovers?|polos?|blouses?|kurtas?|kurtis?|vests?|waistcoats?|skirts?|frocks?|jumpsuits?)\b"
    r"|\bdress(es)?\b(?!\s*(pants?|trousers?)\b)"  # a "dress pant" is a trouser
)


def product_conflicts_with_category(
    title: str,
    tags: list[str],
    exact_category: str | None,
) -> bool:
    """Returns True if a product clearly belongs to a CONFLICTING category.

    Two checks:
    1. Standard keyword-in-blob check against conflict sets.
    2. Strict traditional attire exclusions: when user requests a Western garment
       (e.g., suit, blazer, trouser), we strictly block traditional Eastern items.
    3. Primary garment detection: if the product title starts with a conflicting garment.
    """
    if not exact_category:
        return False

    blob = f"{title} {' '.join(tags)}".lower()

    # a crop top, skirt or Western dress is never an Eastern set (24 Nov 2026)
    if exact_category in WESTERN_WOMEN_CATEGORIES and _EASTERN_PIECE.search(blob):
        return True
    # Pakistani stores call their ready-to-wear suits "dresses" ("RTW | DRESS", "Women's Suit")
    if exact_category == "western-dress" and _EASTERN_DRESS.search(blob):
        return True

    # ── Strict Western ↔ Eastern Hard Block Heuristic ──
    _WESTERN_CATEGORIES = {
        "two-piece-suit",
        "three-piece-suit",
        "blazer",
        "formal-shirt",
        "casual-shirt",
        "trouser",
        "chinos",
        "jeans",
        "casual-trouser-shirt",
    }
    if exact_category in _WESTERN_CATEGORIES:
        traditional_keywords = {
            "kurta", "kameez", "shalwar", "salwar", "pajama", "unstitched",
            "lawn", "embroidered", "printed", "kurti", "sherwani", "waistcoat",
            "dupatta", "chiffon", "silk", "khaddar", "linen", "achkan",
            "prince coat", "princecoat", "nehru", "lawn suit", "unstitched suit",
            "cotton suit", "embellished suit", "matching separates"
        }
        for kw in traditional_keywords:
            if kw in blob:
                # Special exception: allow "linen" or "cotton" for blazers/shirts if not traditional
                if kw in {"linen", "silk"} and any(w in blob for w in ("blazer", "shirt", "pant", "suit")):
                    continue
                return True

    # ── Strict Western-Eastern suiting segregation ──
    if exact_category == "shalwar-kameez":
        western_suit_keywords = {"pent coat", "pentcoat", "two-piece", "three-piece", "coat pant", "blazer", "suit coat", "formal suit", "coat trouser"}
        if any(kw in blob for kw in western_suit_keywords):
            return True

    if exact_category in {"two-piece-suit", "three-piece-suit"}:
        traditional_suit_keywords = {"shalwar", "salwar", "kameez", "qameez", "kurta", "pajama", "sherwani"}
        if any(kw in blob for kw in traditional_suit_keywords):
            return True

    # Bottoms: "denim" also names denim shirts, sweaters and jackets; a product
    # whose own title names a top or outerwear is never a pair of jeans/trousers.
    if exact_category in _BOTTOM_CATEGORIES and _TOP_IN_TITLE.search(title.lower()):
        return True

    if exact_category == "waistcoat":
        western_suit_keywords = {
            "pent coat",
            "pentcoat",
            "two piece suit",
            "three piece suit",
            "2 piece suit",
            "3 piece suit",
            "coat pant",
            "coat trouser",
            "blazer",
            "formal suit",
        }
        if any(kw in blob for kw in western_suit_keywords):
            return True

    conflicts = CATEGORY_CONFLICTS.get(exact_category)
    if conflicts:
        # ── Check 1: standard keyword conflict ──
        for conflicting_cat in conflicts:
            conflict_keywords = CATEGORY_KEYWORDS.get(conflicting_cat, set())
            if exact_category == "shalwar-kameez" and conflicting_cat in {
                "two-piece-suit",
                "three-piece-suit",
            }:
                conflict_keywords = {
                    kw for kw in conflict_keywords if kw not in {"suit", "suits"}
                }
            if any(kw in blob for kw in conflict_keywords):
                return True

    # ── Check 3: primary garment detection ──
    title_lower = title.lower().strip()
    for phrase in _MULTI_WORD_GARMENTS:
        if title_lower.startswith(phrase):
            primary_category = CATEGORY_MAP.get(phrase)
            if primary_category and conflicts and primary_category in conflicts:
                return True
            break  # found the primary, stop looking

    return False
