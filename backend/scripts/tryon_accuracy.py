"""Accuracy of the live try-on on VITON-HD test pairs with a ground truth (2 Dec 2026).

    PYTHONPATH=data/metricslib .venv-cpu\\Scripts\\python scripts\\tryon_accuracy.py RESULTS_DIR TEST_DIR

"Paired" test: the person's own garment is put back on them, so the original photo is the right answer.
Scores, per pair and on average:
* SSIM (structure, 0..1, higher = closer) and LPIPS (AlexNet, 0..1, lower = closer to a human eye)
  on the whole picture at 768x1024, the way the IDM-VTON paper reports them;
* the same inside the clothing area only (VITON-HD's agnostic mask, cropped to its box), which is
  stricter: our pipeline keeps the face, hands and background from the photo, so the whole-picture
  score also counts pixels the model never drew.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import lpips
import numpy as np
import torch
from PIL import Image
from skimage.metrics import structural_similarity

W, H = 768, 1024


def _arr(p: Path, mode: str = "RGB") -> np.ndarray:
    return np.asarray(Image.open(p).convert(mode).resize((W, H), Image.Resampling.LANCZOS))


def main() -> int:
    results, test = Path(sys.argv[1]), Path(sys.argv[2])
    net = lpips.LPIPS(net="alex", verbose=False)

    def lp(a: np.ndarray, b: np.ndarray) -> float:
        t = [torch.from_numpy(x).permute(2, 0, 1)[None].float() / 127.5 - 1 for x in (a, b)]
        with torch.no_grad():
            return float(net(*t))

    rows = []
    for res in sorted(results.glob("v*_00.jpg")):
        sid = res.stem[1:]
        gt_p, mask_p = test / f"{sid}.jpg", test / f"{sid}_mask.png"
        if not gt_p.exists():
            continue
        out, gt = _arr(res), _arr(gt_p)
        row = {"pair": sid,
               "ssim": structural_similarity(out, gt, channel_axis=2, data_range=255),
               "lpips": lp(out, gt)}
        if mask_p.exists():
            m = _arr(mask_p, "L") > 127
            ys, xs = np.nonzero(m)
            y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
            row["ssim_cloth"] = structural_similarity(out[y0:y1, x0:x1], gt[y0:y1, x0:x1], channel_axis=2,
                                                      data_range=255)
            row["lpips_cloth"] = lp(out[y0:y1, x0:x1], gt[y0:y1, x0:x1])
        rows.append(row)
        print(json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in row.items()}))

    keys = [k for k in rows[0] if k != "pair"]
    mean = {k: round(float(np.mean([r[k] for r in rows])), 4) for k in keys}
    sd = {k: round(float(np.std([r[k] for r in rows])), 4) for k in keys}
    summary = {"pairs": len(rows), "mean": mean, "std": sd}
    print(json.dumps(summary, indent=1))
    (results / "accuracy.json").write_text(json.dumps({"rows": rows, **summary}, indent=1, default=float))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
