"""Every stage of a saved try-on side by side, to find which stage causes a fault (1 Dec 2026).

The "SmartFit Virtual Try-On: Problems, Fixes and Debugging Prompt" review asked, before any fix, for
the output of each stage of a faulty result. The GPU already saves them (modal_app.generate(save_as=...)
writes <name>_replay.npz); this lays them out on one sheet, on this PC, without the GPU:

    .venv-cpu\\Scripts\\python scripts\\tryon_stages.py X_replay.npz out.jpg [--layer 1]

Panels (window of pass 1, 768x1024 each): the photo window the model got, the paint mask on it (red),
the person's parsing, the model's raw drawing, its parsing, the BiRefNet cut-out, the plate (LaMa's
background without the person), what lay under the new garment ('base'), the garment's weight
('alpha') and the final picture. Colours of the parsing: see PARSE_COLOURS.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

PANEL = (384, 512)
# ATR labels (person_keep.py): 0 bg, 1 hat, 2 hair, 3 sunglasses, 4 upper, 5 skirt, 6 pants, 7 dress, 8 belt,
# 9/10 shoes, 11 face, 12/13 legs, 14/15 arms, 16 bag, 17 scarf, 18 neck
PARSE_COLOURS = np.array([
    (0, 0, 0), (120, 60, 0), (90, 50, 20), (60, 60, 60), (230, 60, 60), (240, 160, 40), (60, 90, 230),
    (200, 60, 200), (120, 120, 120), (40, 40, 40), (40, 40, 40), (250, 210, 170), (110, 200, 110),
    (110, 200, 110), (240, 230, 90), (240, 230, 90), (90, 200, 220), (180, 120, 220), (255, 180, 200),
], dtype=np.uint8)


def load(path: str) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as d:
        return {k: d[k] for k in d.files}


def colour_parse(parse: np.ndarray) -> Image.Image:
    return Image.fromarray(PARSE_COLOURS[np.clip(parse, 0, len(PARSE_COLOURS) - 1)])


def overlay(img: Image.Image, mask: np.ndarray, colour=(255, 0, 0), share: float = 0.45) -> Image.Image:
    base = np.asarray(img.convert("RGB").resize(PANEL), dtype=np.float32)
    m = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).resize(PANEL, Image.NEAREST)) > 127
    base[m] = base[m] * (1 - share) + np.array(colour, dtype=np.float32) * share
    return Image.fromarray(base.astype(np.uint8))


def window(full: np.ndarray, box) -> Image.Image:
    img = Image.fromarray(full)
    return img.crop(tuple(int(v) for v in box)) if box is not None and len(box) == 4 else img


def sheet(d: dict, layer: int = 1) -> Image.Image:
    p = f"l{layer}_"
    box = d.get(p + "box")
    panels: list[tuple[str, Image.Image]] = [
        ("photo window", Image.fromarray(d[p + "work"])),
        ("paint mask", overlay(Image.fromarray(d[p + "work"]), d[p + "paint"])),
        ("keep (head/hands)", overlay(Image.fromarray(d[p + "work"]), d[p + "keep"], (0, 200, 0))),
        ("person parsing", colour_parse(d[p + "orig_parse"])),
        ("raw diffusion", Image.fromarray(d[p + "out"])),
        ("its parsing", colour_parse(d[p + "gen_parse"])),
    ]
    if p + "matte" in d:
        panels.append(("BiRefNet cut-out", Image.fromarray(d[p + "matte"])))
    panels += [
        ("plate (LaMa bg)", window(d["plate"], box)),
        ("base under garment", window(d[p + "base"], box)) if p + "base" in d else ("base", Image.new("RGB", PANEL)),
        ("alpha", Image.fromarray(d[p + "alpha"])) if p + "alpha" in d else ("alpha", Image.new("RGB", PANEL)),
        ("final", window(d[p + "picture"], box)),
    ]
    cols = 6
    rows = (len(panels) + cols - 1) // cols
    out = Image.new("RGB", (cols * PANEL[0], rows * (PANEL[1] + 18)), "white")
    draw = ImageDraw.Draw(out)
    for i, (name, img) in enumerate(panels):
        x, y = (i % cols) * PANEL[0], (i // cols) * (PANEL[1] + 18)
        out.paste(img.convert("RGB").resize(PANEL), (x, y + 18))
        draw.text((x + 4, y + 3), name, fill="black")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("replay")
    ap.add_argument("out")
    ap.add_argument("--layer", type=int, default=1)
    a = ap.parse_args()
    sheet(load(a.replay), a.layer).save(a.out, quality=90)
    print("saved", a.out)


if __name__ == "__main__":
    main()
