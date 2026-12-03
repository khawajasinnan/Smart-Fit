"""The stylist characters from the user's UI images (25 Nov 2026): each pose cropped (src/*.png),
enlarged 4x with Real-ESRGAN x4plus anime (BSD-3, xinntao), cut out with BiRefNet-lite (MIT) and
saved as transparent WebP in assets/mascot/v2/.

    cd backend
    $env:PYTHONPATH="data/pylib"; .venv-cpu\\Scripts\\python ..\\frontend\\tool\\mascot_v2\\make_mascot.py

Needs backend/data/upscale/RealESRGAN_x4plus_anime_6B.pth and backend/data/matting/birefnet-lite.onnx
(both gitignored). Runs on the CPU (a few minutes).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
FRONTEND = HERE.parents[1]
BACKEND = FRONTEND.parent / "backend"
sys.path.insert(0, str(BACKEND))

from services.tryon import person_keep as pk  # noqa: E402  (matte_input / matte_output)

OUT = FRONTEND / "assets" / "mascot" / "v2"
TARGET_H = 900  # px: sharp at 300 logical px on a 3x phone
UPSCALER = BACKEND / "data" / "upscale" / "RealESRGAN_x4plus_anime_6B.pth"
MATTE = BACKEND / "data" / "matting" / "birefnet-lite.onnx"


def upscale(img: Image.Image, model, tile: int = 160, pad: int = 12) -> Image.Image:
    """4x in tiles (with a margin, cut off again) so it fits in this PC's memory."""
    import torch

    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    h, w = a.shape[:2]
    out = np.zeros((h * 4, w * 4, 3), np.float32)
    for y0 in range(0, h, tile):
        for x0 in range(0, w, tile):
            y1, x1 = min(h, y0 + tile), min(w, x0 + tile)
            py0, px0, py1, px1 = max(0, y0 - pad), max(0, x0 - pad), min(h, y1 + pad), min(w, x1 + pad)
            x = torch.from_numpy(a[py0:py1, px0:px1]).permute(2, 0, 1)[None]
            with torch.no_grad():
                y = model(x).clamp(0, 1)[0].permute(1, 2, 0).numpy()
            oy, ox = (y0 - py0) * 4, (x0 - px0) * 4
            out[y0 * 4:y1 * 4, x0 * 4:x1 * 4] = y[oy:oy + (y1 - y0) * 4, ox:ox + (x1 - x0) * 4]
    return Image.fromarray((out * 255).round().astype(np.uint8))


def cut_out(img: Image.Image, session) -> Image.Image:
    alpha = pk.matte_output(session.run(None, {session.get_inputs()[0].name: pk.matte_input(img)})[0])
    a = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8)).resize(img.size, Image.BILINEAR)
    rgba = img.convert("RGBA")
    rgba.putalpha(a.point(lambda v: 0 if v < 24 else (255 if v > 232 else v)))  # crisp, no faint halo
    return rgba


def main() -> None:
    import onnxruntime as ort
    import torch
    from spandrel import ModelLoader

    torch.set_num_threads(8)
    model = ModelLoader().load_from_file(str(UPSCALER)).model.eval()
    session = ort.InferenceSession(str(MATTE), providers=["CPUExecutionProvider"])
    OUT.mkdir(parents=True, exist_ok=True)
    for src in sorted((HERE / "src").glob("*.png")):
        img = Image.open(src).convert("RGB")
        if img.height > 700:  # the genie is already large: 2x is enough
            img = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
        big = upscale(img, model)
        rgba = cut_out(big, session)
        box = rgba.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        if box:
            rgba = rgba.crop(box)
        rgba = rgba.resize((round(rgba.width * TARGET_H / rgba.height), TARGET_H), Image.LANCZOS)
        rgba.save(OUT / f"{src.stem}.webp", "WEBP", quality=90, method=6)
        print(src.stem, rgba.size)


if __name__ == "__main__":
    main()
