"""Pack rendered PNG frames: WebP turntable frames for the app, or one preview sheet.

    python pack.py <raw_dir> <out_dir> <name> frames|preview

Frames are cropped to one shared box (the union of every frame's opaque pixels, so the garment
never jumps while it turns) and saved as WebP with alpha.
"""

import sys
from pathlib import Path

from PIL import Image

raw, out, name, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
files = sorted(raw.glob("*.png"))
frames = [Image.open(f).convert("RGBA") for f in files]

if mode == "preview":
    w, h = frames[0].size
    sheet = Image.new("RGBA", (w * len(frames), h), (42, 31, 40, 255))
    for i, f in enumerate(frames):
        sheet.alpha_composite(f, (i * w, 0))
    sheet.convert("RGB").resize((w * len(frames) // 2, h // 2), Image.LANCZOS).save(out / f"{name}.png")
    sys.exit(0)

# one crop box for all frames, with a small margin
box = None
for f in frames:
    b = f.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if b:
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
w, h = frames[0].size
m = 8
box = (max(0, box[0] - m), max(0, box[1] - m), min(w, box[2] + m), min(h, box[3] + m))
if mode == "loader":  # the app's loader: 160x160 PNGs, the garment centred (assets/loader/cloth_NN.png)
    for i, f in enumerate(frames):
        g = f.crop(box)
        scale = 148 / max(g.size)
        g = g.resize((round(g.width * scale), round(g.height * scale)), Image.LANCZOS)
        tile = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        tile.alpha_composite(g, ((160 - g.width) // 2, (160 - g.height) // 2))
        tile.save(out / f"cloth_{i:02d}.png", optimize=True)
    print(f"{name}: {len(frames)} loader frames")
    sys.exit(0)
if mode == "still":  # one picture (the fit guide): <out>/<name>.webp, uncropped so fits compare
    p = out / f"{name}.webp"
    frames[0].save(p, "WEBP", quality=85, method=6)
    print(f"{name}: still {box[2] - box[0]}x{box[3] - box[1]}, {p.stat().st_size / 1024:.0f} KB")
    sys.exit(0)
for old in out.glob("*.webp"):
    old.unlink()
total = 0
for i, f in enumerate(frames):
    p = out / f"{i:02d}.webp"
    f.crop(box).save(p, "WEBP", quality=80, method=6)
    total += p.stat().st_size
print(f"{name}: crop {box[2] - box[0]}x{box[3] - box[1]}, {len(frames)} frames, {total / 1024:.0f} KB")
