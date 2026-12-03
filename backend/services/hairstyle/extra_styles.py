"""The gallery's extra hairstyles and the lengths it shows (2 Dec 2026, the user: "add all types of
hairstyle ... for men shows only men hair style and for women it shows women only").

EXTRA_STYLES: common cuts the CelebAMask-HQ catalog lacks (fades, undercut, pompadour, man bun, braids,
ponytails ...). Each is drawn once on a featureless mannequin head by Qwen-Image-Edit
(scripts/make_gallery_styles.py) starting from `source`, a catalog cut-out of the same gender whose
anchors the head keeps; the picture is stored as catalog/<id>.jpg and is the gallery tile and the guide
Qwen gets when drawing the style on a user. HairFast and the 2D overlay can't draw these (no cut-out of
real hair): they are offered only while the AI drawing (Qwen) is on.

GALLERY_LENGTH: the length each style is shown under. The catalog's own lengths were measured from the
masks and put "Sleek Low Bun" under short and "Blunt Bangs Bob" under long, so the filters looked broken.
"""

from __future__ import annotations

# id, name, what makes it (Qwen's instruction and the card), gender, gallery length, the cut-out it starts from
EXTRA_STYLES: list[dict] = [
    # ── men ──
    {"id": "x-male-low-fade", "name": "Low Fade with Textured Top", "gender": "male", "length": "short",
     "traits": "the sides and back clearly faded from bare skin at the bottom to very short stubble above the ears, a textured 4-5 cm top pushed forward",
     "source": "male-short-straight-12242"},
    {"id": "x-male-skin-fade-crop", "name": "Skin Fade French Crop", "gender": "male", "length": "short",
     "traits": "the sides clearly faded down to bare skin, a short textured top with a short blunt fringe",
     "source": "male-short-straight-28178"},
    {"id": "x-male-undercut", "name": "Undercut", "gender": "male", "length": "short",
     "traits": "sides and back clipped very short, a longer top swept back, a sharp line between them",
     "source": "male-short-wavy-7451"},
    {"id": "x-male-pompadour", "name": "Pompadour", "gender": "male", "length": "short",
     "traits": "a high, full top brushed up and back, short tapered sides",
     "source": "male-short-wavy-25386"},
    {"id": "x-male-faux-hawk", "name": "Faux Hawk", "gender": "male", "length": "short",
     "traits": "short sides, the top styled up into a ridge down the middle",
     "source": "male-short-straight-18053"},
    {"id": "x-male-taper-side-part", "name": "Taper Fade Side Part", "gender": "male", "length": "short",
     "traits": "a hard side part, sides tapered short, a neat combed top",
     "source": "male-short-straight-1814"},
    {"id": "x-male-curly-taper", "name": "Curly Top with Taper", "gender": "male", "length": "short",
     "traits": "short tapered sides, a full top of tight natural curls",
     "source": "male-short-wavy-18903"},
    {"id": "x-male-curtains", "name": "Curtain Hair (Middle Part)", "gender": "male", "length": "medium",
     "traits": "medium length, a middle part, curtains framing the forehead, ends over the ears",
     "source": "male-short-straight-bangs-12998"},
    {"id": "x-male-flow", "name": "Medium Flow", "gender": "male", "length": "medium",
     "traits": "medium length brushed back, the ends flowing behind the ears to the nape",
     "source": "male-short-wavy-27453"},
    {"id": "x-male-wolf-cut", "name": "Wolf Cut", "gender": "male", "length": "medium",
     "traits": "a shaggy layered medium cut, volume on top, wispy layers down to the neck",
     "source": "male-long-straight-bangs-13486"},
    {"id": "x-male-long-waves", "name": "Long Loose Waves", "gender": "male", "length": "long",
     "traits": "shoulder-length loose waves, a middle part",
     "source": "male-long-wavy-15680"},
    {"id": "x-male-man-bun", "name": "Man Bun", "gender": "male", "length": "updo",
     "traits": "long hair pulled back smoothly and tied in a bun at the back of the crown",
     "source": "male-long-straight-11275"},
    {"id": "x-male-top-knot", "name": "Top Knot with Undercut", "gender": "male", "length": "updo",
     "traits": "sides and back clipped short, the long top tied in a knot on the crown",
     "source": "male-short-wavy-7451"},
    {"id": "x-male-low-ponytail", "name": "Low Ponytail", "gender": "male", "length": "updo",
     "traits": "long hair combed back and tied low at the nape",
     "source": "male-long-straight-12479"},
    # ── women ──
    {"id": "x-female-asymmetric-bob", "name": "Asymmetric Bob", "gender": "female", "length": "short",
     "traits": "a sleek bob, shorter at the back, one side longer to the jaw",
     "source": "female-short-wavy-3794"},
    {"id": "x-female-feathered", "name": "Feathered Layers", "gender": "female", "length": "medium",
     "traits": "shoulder-length hair with soft feathered layers flicked away from the face",
     "source": "female-medium-straight-7616"},
    {"id": "x-female-wolf-cut", "name": "Wolf Cut", "gender": "female", "length": "medium",
     "traits": "a shaggy layered cut, volume on the crown, wispy layers and curtain bangs",
     "source": "female-medium-straight-23309"},
    {"id": "x-female-face-framing", "name": "Shoulder Length with Face-Framing Layers", "gender": "female",
     "length": "medium", "traits": "straight shoulder-length hair, front layers framing the face",
     "source": "female-medium-straight-7616"},
    {"id": "x-female-butterfly", "name": "Butterfly Cut", "gender": "female", "length": "long",
     "traits": "long hair with many short face-framing layers and bouncy volume",
     "source": "female-long-wavy-11092"},
    {"id": "x-female-curtain-bangs", "name": "Long Hair with Curtain Bangs", "gender": "female", "length": "long",
     "traits": "long straight hair, soft curtain bangs parted in the middle",
     "source": "female-long-straight-779"},
    {"id": "x-female-beach-waves", "name": "Beach Waves", "gender": "female", "length": "long",
     "traits": "long hair in loose, tousled beach waves",
     "source": "female-long-wavy-18057"},
    {"id": "x-female-long-curls", "name": "Long Curls", "gender": "female", "length": "long",
     "traits": "long hair in full, defined spiral curls",
     "source": "female-long-wavy-18057"},
    {"id": "x-female-half-up", "name": "Half-Up Half-Down", "gender": "female", "length": "long",
     "traits": "long hair, the top half tied back, the rest falling loose",
     "source": "female-long-straight-14231"},
    {"id": "x-female-high-ponytail", "name": "High Ponytail", "gender": "female", "length": "updo",
     "traits": "hair pulled back smoothly into a high ponytail on the crown",
     "source": "female-long-straight-1463"},
    {"id": "x-female-low-ponytail", "name": "Sleek Low Ponytail", "gender": "female", "length": "updo",
     "traits": "a middle part, hair pulled back sleekly into a low ponytail",
     "source": "female-long-straight-1463"},
    {"id": "x-female-messy-bun", "name": "Messy Bun", "gender": "female", "length": "updo",
     "traits": "hair gathered into a loose messy bun on top of the head, a few strands framing the face",
     "source": "female-short-straight-23783"},
    {"id": "x-female-french-braid", "name": "French Braid", "gender": "female", "length": "updo",
     "traits": "hair woven into one French braid from the crown down the back",
     "source": "female-long-straight-1463"},
    {"id": "x-female-side-braid", "name": "Side Braid", "gender": "female", "length": "updo",
     "traits": "long hair in a loose braid falling over one shoulder",
     "source": "female-long-straight-14231"},
]

# the catalog's own styles: the length the gallery shows them under (by catalog id)
GALLERY_LENGTH: dict[str, str] = {
    # men
    "male-short-straight-28178": "short", "male-short-wavy-7451": "short", "male-short-straight-21691": "short",
    "male-short-straight-10907": "short", "male-short-wavy-10696": "short", "male-short-wavy-18903": "short",
    "male-short-straight-18053": "short", "male-short-straight-16460": "short", "male-short-straight-26964": "short",
    "male-short-wavy-25386": "short", "male-short-straight-12242": "short", "male-short-wavy-19024": "short",
    "male-short-straight-240": "short", "male-short-straight-15752": "short", "male-short-straight-1814": "short",
    "male-short-straight-bangs-19829": "short",
    "male-short-straight-bangs-13402": "medium", "male-short-straight-bangs-12998": "medium",
    "male-short-wavy-bangs-6590": "medium", "male-short-wavy-18154": "medium", "male-short-straight-bangs-8919": "medium",
    "male-short-wavy-bangs-10536": "medium", "male-short-wavy-27453": "medium", "male-short-straight-bangs-28168": "medium",
    "male-long-straight-27143": "medium",
    "male-long-wavy-15680": "long", "male-long-straight-11275": "long", "male-long-straight-bangs-13486": "long",
    "male-long-straight-12479": "long", "male-long-straight-bangs-16860": "long", "male-long-wavy-bangs-29420": "long",
    # women
    "female-short-straight-bangs-12886": "short", "female-short-wavy-3794": "short",
    "female-short-straight-bangs-22109": "short", "female-short-straight-bangs-17521": "short",
    "female-short-straight-bangs-17986": "short", "female-short-straight-bangs-12186": "short",
    "female-short-straight-bangs-3410": "short",
    "female-short-straight-bangs-5232": "medium", "female-medium-straight-23309": "medium",
    "female-medium-straight-7616": "medium", "female-medium-wavy-bangs-29008": "medium",
    "female-long-straight-bangs-20210": "medium", "female-short-straight-10053": "medium",
    "female-long-straight-bangs-17885": "long", "female-long-wavy-11092": "long", "female-long-wavy-18057": "long",
    "female-long-wavy-4214": "long", "female-long-straight-443": "long", "female-long-straight-779": "long",
    "female-long-straight-bangs-21116": "long", "female-long-straight-14231": "long",
    "female-long-straight-1463": "updo", "female-short-straight-23783": "updo", "female-short-straight-2754": "updo",
}
