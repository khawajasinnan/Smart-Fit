"""The neo-brutalist stylists (30 Nov 2026): Zeno (was Zayn) and Aiza in the flat comic style of the
user's reference picture. 16 poses made with an AI image tool and approved by the user
(datasets/stylists-2026-11-30/raw, gitignored). Each pose is cut out with BiRefNet-lite (MIT),
trimmed, sized and saved as transparent WebP in assets/mascot/v3/, plus a round-ready head crop
(avatar_zeno.webp / avatar_aiza.webp) from the "present" pose.

    cd backend
    $env:PYTHONPATH="data/pylib"; .venv-cpu\\Scripts\\python ..\\frontend\\tool\\mascot_v3\\make_mascot.py

Needs backend/data/matting/birefnet-lite.onnx (gitignored). CPU, about a minute.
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

RAW = FRONTEND.parent / "datasets" / "stylists-2026-11-30" / "raw"
OUT = FRONTEND / "assets" / "mascot" / "v3"
MATTE = BACKEND / "data" / "matting" / "birefnet-lite.onnx"
TARGET_H = 900  # px: sharp at 300 logical px on a 3x phone
POSES = ("present", "wave", "think", "listen", "excited", "wink", "love", "confused")


def cut_out(img: Image.Image, session) -> Image.Image:
    alpha = pk.matte_output(session.run(None, {session.get_inputs()[0].name: pk.matte_input(img)})[0])
    a = Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8)).resize(img.size, Image.BILINEAR)
    rgba = img.convert("RGBA")
    rgba.putalpha(a.point(lambda v: 0 if v < 24 else (255 if v > 232 else v)))  # crisp, no faint halo
    return rgba


def trim(rgba: Image.Image) -> Image.Image:
    box = rgba.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    return rgba.crop(box) if box else rgba


def head_crop(rgba: Image.Image) -> Image.Image:
    """A square around the head: the figure's top rows, centred on where the hair/face is."""
    a = np.asarray(rgba.getchannel("A")) > 24
    h, w = a.shape
    top = int(np.argmax(a.any(axis=1)))
    band = a[top: top + int(0.16 * h)]
    cols = np.where(band.any(axis=0))[0]
    cx = int(cols.mean()) if cols.size else w // 2
    side = int(0.30 * h)
    x0 = max(0, min(w - side, cx - side // 2))
    y0 = max(0, top - int(0.02 * h))
    return rgba.crop((x0, y0, x0 + side, y0 + side)).resize((320, 320), Image.LANCZOS)


def main() -> None:
    import onnxruntime as ort

    OUT.mkdir(parents=True, exist_ok=True)
    opts = ort.SessionOptions()
    opts.enable_cpu_mem_arena = False
    session = ort.InferenceSession(str(MATTE), opts, providers=["CPUExecutionProvider"])
    for who in ("zeno", "aiza"):
        for pose in POSES:
            src = Image.open(RAW / f"{who}_{pose}.png").convert("RGB")
            fig = trim(cut_out(src, session))
            fig = fig.resize((round(fig.width * TARGET_H / fig.height), TARGET_H), Image.LANCZOS)
            fig.save(OUT / f"{who}_{pose}.webp", "WEBP", quality=90, method=6)
            if pose == "present":
                head_crop(fig).save(OUT / f"avatar_{who}.webp", "WEBP", quality=92, method=6)
            print(f"{who}_{pose}: {fig.size}")


if __name__ == "__main__":
    main()
