"""Real names for the catalog hairstyles (24 Nov 2026: every style was called "Short straight cut" or
"Long wavy hair"), and the reference photos that are left out.

Named by looking at each CelebAMask-HQ reference photo (keyed by its number, the catalog entry's
"source"). The user's own hair colour is kept in the preview, so names never say a colour. A name
only claims what the photo shows (no "low fade" where no fade can be seen).

Left out: references whose hair HairFast can't read (a hat, hood, headwrap, veil or headband on it,
a hand or an object over it, the top of the head blurred or cut off) and one child: the hair
transfer copies the reference's hair outline, so these gave the "pasted wig" look.
"""

from __future__ import annotations

# CelebA number -> (name, what makes the style)
STYLE_NAMES: dict[str, tuple[str, str]] = {
    # women
    "5232": ("Shoulder-Length Cut with Full Bangs", "shoulder length, full straight bangs, smooth ends"),
    "10053": ("Sleek Middle Part", "centre parting, smoothed flat, worn behind the shoulders"),
    "12886": ("Classic Bob with Bangs", "chin length, rounded, soft bangs"),
    "23309": ("Choppy Shag with Bangs", "layered and textured, choppy bangs, lots of movement"),
    "3794": ("Wavy Short Bob", "above the jaw, soft waves, side parting"),
    "7616": ("Lob (Long Bob)", "collarbone length, side parting, smooth"),
    "22109": ("Side-Swept Pixie Bob", "short, long side-swept fringe, airy"),
    "17885": ("Long Layers with Side-Swept Bangs", "long, face-framing layers, side bangs"),
    "1463": ("Sleek Slicked-Back", "pulled straight back, polished, off the face"),
    "11092": ("Long Layers", "long, soft layers, natural parting"),
    "20210": ("Blunt Bangs Bob", "jaw length, heavy blunt bangs"),
    "29008": ("Layered Bob", "chin length, layered, soft volume"),
    "18057": ("Long Soft Waves", "long, loose waves, centre parting"),
    "17521": ("French Bob with Bangs", "short rounded bob, short blunt bangs"),
    "4214": ("Long Straight, Middle Part", "long, straight, centre parting"),
    "23783": ("Soft Pulled-Back Updo", "pulled back loosely, soft strands at the face"),
    "2754": ("Sleek Low Bun", "smooth, pulled back tight, off the face"),
    "443": ("Sleek Long Straight", "long, glossy, straight, side parting"),
    "17986": ("Tousled Short Bob", "short, messy texture, soft fringe"),
    "779": ("Long Straight Hair", "long, straight, centre parting"),
    "21116": ("Long Hair with Side Bangs", "long, straight, side-swept bangs"),
    "12186": ("Short Curly Set", "short, set curls, volume on top"),
    "3410": ("Pixie Cut", "very short, volume on top, side-swept"),
    "14231": ("Long Side-Parted Hair", "long, straight, deep side parting"),
    # men
    "28178": ("Short Crew Cut", "short all over, neat, natural hairline"),
    "7451": ("Short Slick Back", "short, combed back, tidy sides"),
    "21691": ("Short Side-Swept Cut", "short, swept to the side, textured"),
    "10907": ("Short Textured Fringe", "short, light fringe, textured top"),
    "13402": ("Textured Fringe (Mop Top)", "fuller top falling forward into a fringe"),
    "12998": ("Curtain Fringe", "medium top, fringe parted in the middle"),
    "10696": ("Messy Short Crop", "short, tousled, piecey texture"),
    "18903": ("Short Curly Crop", "short, natural curls"),
    "6590": ("Medium Messy Fringe", "medium length, messy, side fringe"),
    "18053": ("Spiky Short Cut", "short, spiked up"),
    "15680": ("Shoulder-Length Middle Part", "shoulder length, centre parting"),
    "11275": ("Long Straight Middle Part", "long, straight, centre parting"),
    "13486": ("Shaggy Layers", "medium, shaggy layers, fringe"),
    "12479": ("Long Layered Cut", "long, layered, swept back from the face"),
    "27143": ("Medium Flipped Layers", "medium length, ends flipped out"),
    "16860": ("Long Side-Parted Hair", "long, straight, side parting"),
    "16460": ("Buzz Cut", "very short all over"),
    "26964": ("Classic Short Back and Sides", "short and neat, tidy top"),
    "25386": ("Textured Quiff", "short sides, top swept up and back"),
    "18154": ("Slicked-Back Long Hair", "long, combed straight back"),
    "12242": ("Classic Side Part", "short, neat side parting"),
    "8919": ("Tousled Side Sweep", "medium top, tousled, swept to one side"),
    "10536": ("Messy Curly Mop", "medium, loose messy curls"),
    "19829": ("Korean Side-Swept Fringe", "full top, long fringe swept to the side"),
    "27453": ("Swept-Back Medium", "medium length, swept back"),
    "19024": ("Curly Short Back", "short, curly, natural"),
    "28168": ("Shaggy Fringe", "medium, shaggy, fringe over the forehead"),
    "29420": ("Messy Layered Fringe", "medium layers, messy fringe"),
    "240": ("Close Buzz Cut", "clipped very close"),
    "15752": ("Shaved Buzz", "almost shaved, clean"),
    "1814": ("Swept Side Part", "short, side parting, swept over"),
}

# references left out (see the module doc): CelebA numbers
DROPPED: frozenset[str] = frozenset({
    # women: veil + hat, blurred top, curly updo with a kitten, blurred top, updo with a headpiece, a child,
    # tousled and blurred, hands on the head (2), blurred top, beanie, wet and blurred, blurred top, hood,
    # headwrap, headband
    "20898", "27437", "14395", "28984", "153", "1661", "3005", "9168", "25936", "2795", "1938", "18760",
    "20498", "22265", "5913", "3359",
    # men: blurred grey top, balding and blurred, a device by the face, hands on the head and sunglasses,
    # sunglasses, blurred top, fringe over the eye and blurred, microphone and open mouth, a woman
    "10060", "28520", "8783", "13190", "20270", "10623", "11482", "20048", "3234",
})
