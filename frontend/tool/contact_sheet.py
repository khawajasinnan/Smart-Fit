"""Contact sheets of the screenshot review (test/screenshots, SF_SCREENSHOT_DIR): 6 screens per sheet.

    python tool/contact_sheet.py D:/Smart-Fit/datasets/ui-review-2026-11-30 [light|dark]
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

folder = Path(sys.argv[1])
mode = sys.argv[2] if len(sys.argv) > 2 else "light"
files = sorted(p for p in folder.glob(f"*_{mode}.png"))
out = folder / "sheets"
out.mkdir(exist_ok=True)
H = 760
for n in range(0, len(files), 6):
    ims = []
    for f in files[n:n + 6]:
        im = Image.open(f).convert("RGB")
        im = im.resize((int(im.width * H / im.height), H))
        ims.append((f.stem, im))
    sheet = Image.new("RGB", (sum(i.width for _, i in ims) + 10 * len(ims), H + 18), "white")
    d = ImageDraw.Draw(sheet)
    x = 0
    for name, im in ims:
        d.text((x + 2, 2), name, fill="black")
        sheet.paste(im, (x, 18))
        x += im.width + 10
    sheet.save(out / f"{mode}_{n // 6:02d}.jpg", quality=82)
print(f"{len(files)} screens -> {out}")
