"""Draw the gallery's extra hairstyles once, each on a plain mannequin head (2 Dec 2026, the user: "add all
types of hairstyle ... for men shows only men hair style and for women ... women only").

The CelebAMask-HQ catalog has 55 usable cut-outs and lacks common cuts (fades, undercut, man bun, braids,
ponytail ...). Qwen-Image-Edit (qwen_hair_app.py, QwenHair.draw) draws each missing style on a featureless
mannequin, starting from a catalog cut-out of the same gender (so the head sits where that cut-out's
anchors say). The picture is the gallery tile and the guide Qwen gets when drawing it on a user.

    .venv-cpu\Scripts\python scripts\make_gallery_styles.py OUT_DIR [--only id1,id2]
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.hairstyle.extra_styles import EXTRA_STYLES  # noqa: E402

CATALOG = Path(__file__).resolve().parents[1] / "services" / "hairstyle" / "catalog"


def mannequin_prompt(name: str, traits: str) -> str:
    return (
        f"Redraw this picture as a {name} hairstyle ({traits}) worn on a smooth, featureless, matte light-grey "
        "mannequin head with a neck and no face details (no eyes, nose or mouth), front view, centred, the "
        "head the same size and in the same place as the hair in this picture. Natural dark brown hair, "
        "realistic hair strands, plain very light grey background, soft studio light. Only the head and the hair."
    )


def base_image(source_id: str) -> bytes:
    rgba = Image.open(CATALOG / f"{source_id}.png").convert("RGBA")
    grey = Image.new("RGBA", rgba.size, (225, 225, 225, 255))
    buf = io.BytesIO()
    Image.alpha_composite(grey, rgba).convert("RGB").save(buf, "JPEG", quality=94)
    return buf.getvalue()


def main() -> None:
    import modal

    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    only = {s for s in a.only.split(",") if s}
    todo = [s for s in EXTRA_STYLES if not only or s["id"] in only]
    draw = modal.Cls.from_name("smartfit-qwenhair", "QwenHair")().draw
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    todo = [s for s in todo if not (out / f"{s['id']}.jpg").exists()]  # done ones are kept (resumable)
    calls = {s["id"]: draw.spawn(base_image(s["source"]), mannequin_prompt(s["name"], s["traits"])) for s in todo}
    for sid, call in calls.items():
        try:
            r = call.get(timeout=600)
        except Exception as exc:  # noqa: BLE001 - a dropped connection: run the script again
            print(sid, "FAILED", type(exc).__name__)
            continue
        if r.get("ok"):
            (out / f"{sid}.jpg").write_bytes(r["jpeg"])
            print(sid, "ok", r["seconds"], "s")
        else:
            print(sid, "FAILED", r.get("message"))
    (out / "made.json").write_text(json.dumps([s["id"] for s in todo]), encoding="utf-8")
    _ = np  # (kept for the cut-out step in extra_styles)


if __name__ == "__main__":
    main()
