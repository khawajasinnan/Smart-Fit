"""Crop each group of fit pictures (tees, jeans) to one shared box: no empty margins, and the
cuts keep their sizes relative to each other (a slim tee still looks smaller than an oversized one).

    python crop_fits.py <frontend>/assets/garments/fits        (called by render.mjs)
"""

import sys
from pathlib import Path

from PIL import Image

fits = Path(sys.argv[1])
for group in ("tee_", "jeans_"):
    files = sorted(fits.glob(f"{group}*.webp"))
    if not files:
        continue
    images = {f: Image.open(f).convert("RGBA") for f in files}
    box = None
    for im in images.values():
        b = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box is None:
        continue
    w, h = next(iter(images.values())).size
    m = 6
    box = (max(0, box[0] - m), max(0, box[1] - m), min(w, box[2] + m), min(h, box[3] + m))
    for f, im in images.items():
        if im.size != (w, h):
            continue  # already cropped
        im.crop(box).save(f, "WEBP", quality=85, method=6)
    print(f"{group.rstrip('_')}: {len(files)} pictures cropped to {box[2] - box[0]}x{box[3] - box[1]}")
