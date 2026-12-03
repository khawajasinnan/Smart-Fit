"""Lay a saved hairstyle render on the user's photo again, on this PC (25 Nov 2026).

    modal run services/hairstyle/modal_app.py::smoke --face photo.jpg --style id1,id2 --out DIR --replay
    .venv-cpu\\Scripts\\python scripts\\hair_replay.py DIR\\replay.npz OUT_DIR [--old]

The model's drawing (HairFast) comes from the file; services/hairstyle/paste_back.compose runs here
exactly as on the GPU, so a change to how the new hair is laid into the photo (colour, light, grain,
edges) is seen in seconds instead of a GPU run. --old: without the 25 Nov finishing (for a before/after).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.hairstyle import paste_back as pb  # noqa: E402


def load(path: str) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as d:
        return {k: d[k] for k in d.files}


def styles(d: dict) -> list[str]:
    return sorted({k.split("__")[0] for k in d if k.endswith("__aligned")})


def lay(d: dict, sid: str, finish: bool = True) -> Image.Image:
    pasted = pb.compose(d["photo"], d[f"{sid}__aligned"], d["quad"], d[f"{sid}__labels"], d["old_hair"],
                        d["photo_labels"], plate=d.get("plate"), original_aligned=d.get("face"),
                        orig_labels=d.get("face_labels"), finish=finish, fill=d.get(f"{sid}__fill"),
                        fill_labels=d.get(f"{sid}__fill_labels"))
    x0, y0, x1, y1 = (int(v) for v in d["box"])
    return Image.fromarray(pasted[y0:y1, x0:x1])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("replay")
    ap.add_argument("out")
    ap.add_argument("--old", action="store_true", help="without the 25 Nov 2026 finishing")
    ap.add_argument("--plate", help=".npy background to use instead of the file's (e.g. rebuilt here with LaMa)")
    a = ap.parse_args()
    d = load(a.replay)
    if a.plate:
        d["plate"] = np.load(a.plate)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for sid in styles(d):
        lay(d, sid, finish=not a.old).save(out / f"{sid}{'_old' if a.old else ''}.jpg", quality=94)
        print("wrote", out / f"{sid}.jpg")


if __name__ == "__main__":
    main()
