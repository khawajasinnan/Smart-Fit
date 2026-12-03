"""Smooth 360 turn from the user's FOUR try-on pictures (front, right, back, left): TEST app (29 Nov 2026).

The app's "360 view, 4 photos" mode already gives four try-on pictures, shown 90 degrees apart. This
test turns them into one 3D person with LHM++ (Alibaba, 2026: github.com/aigc3d/LHM-plusplus, code
Apache-2.0, WEIGHTS CC BY-NC 4.0 = research / FYP only), which takes several photos of one person
without camera angles, so the back and sides come from the user's own photos instead of being
invented (the one-photo test in spin360_app.py invents them). The 3D person (Gaussian splats, a
relaxed standing pose) is then turned in front of a still camera with gsplat, 10 degrees a frame.

Test only, no deploy:
    modal run services/tryon/spin360mv_app.py::setup                          # CPU: weights, once
    modal run services/tryon/spin360mv_app.py::rehearse --folder <4 pictures> # CPU: cut-out + imports
    modal run services/tryon/spin360mv_app.py::main --folder <4 pictures>     # GPU: one run
The folder holds result_front/right/back/left.jpg (the app's try-on results).
Results: datasets/tryon-test-kit/spin360mv-2026-11-29/<folder name>/
"""

from __future__ import annotations

import io
import json
import math
from pathlib import Path

import modal

APP_NAME = "smartfit-spin360mv-test"
LHMPP_COMMIT = "906b5d9fb967ab42efb92f6fa55bf22cac86b653"  # aigc3d/LHM-plusplus main, read 29 Nov 2026
MODEL = "LHMPP-700M-PixelShuffle"  # the one its GS export accepts; on ModelScope
MODEL_DIR = f"./pretrained_models/models/Damo_XR_Lab--{MODEL}/snapshots/master"  # where ModelScope put it
REPO = "/root/LHMPP"
VOL_DIR = "/vol/lhmpp"
ANGLES = ("front", "right", "back", "left")

image = (
    # Python 3.11 + gcc: the lessons of spin360_app.py (Modal no longer offers 3.10; Modal's Python is
    # built with clang, so CUDA extensions must be pointed at gcc)
    modal.Image.from_registry("nvidia/cuda:12.1.1-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "wget", "ffmpeg", "libgl1", "libglib2.0-0", "build-essential", "ninja-build")
    .pip_install("torch==2.3.0", "torchvision==0.18.0", "torchaudio==2.3.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .pip_install("xformers==0.0.26.post1", index_url="https://download.pytorch.org/whl/cu121")
    .env({"TORCH_CUDA_ARCH_LIST": "8.0;8.6;8.9", "FORCE_CUDA": "1", "MAX_JOBS": "4", "CC": "gcc", "CXX": "g++"})
    .run_commands(
        f"git clone https://github.com/aigc3d/LHM-plusplus.git {REPO}",
        f"cd {REPO} && git checkout {LHMPP_COMMIT}",
        # pins with no Python 3.11 build -> nearest that has one; chumpy and gsplat installed apart
        f"cd {REPO} && sed -i -e 's/^numpy==1.23.0/numpy==1.23.5/' -e 's/^matplotlib==3.5.3/matplotlib==3.7.5/' "
        "-e '/^chumpy/d' -e '/^gsplat/d' requirements.txt",
        "pip install setuptools==74.0.0 wheel numpy==1.23.5 && pip install --no-build-isolation chumpy",
        f"cd {REPO} && pip install -r requirements.txt",
        "pip install 'rembg[cpu]==2.0.63' onnxruntime==1.18.1",
        "sed -i 's/inspect.getargspec(/inspect.getfullargspec(/' /usr/local/lib/python3.11/site-packages/chumpy/ch.py",
    )
    .run_commands(
        "pip install spconv-cu121",
        "pip install https://data.pyg.org/whl/torch-2.3.0%2Bcu121/torch_scatter-2.1.2%2Bpt23cu121-cp311-cp311-linux_x86_64.whl",
        "pip install fvcore iopath && "
        "pip install --no-build-isolation 'git+https://github.com/facebookresearch/pytorch3d.git@v0.7.7'",
        "pip install --no-build-isolation git+https://github.com/ashawkey/diff-gaussian-rasterization/",
        "pip install --no-build-isolation git+https://github.com/camenduru/simple-knn/",
        f"cd {REPO}/lib/pointops && pip install --no-build-isolation .",
        "pip install gsplat==1.4.0 --index-url https://docs.gsplat.studio/whl/pt23cu121 || pip install gsplat==1.4.0",
    )
    .env({"TORCH_HOME": "/vol/torch", "U2NET_HOME": "/vol/u2net", "MODELSCOPE_CACHE": "/vol/modelscope"})
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("smartfit-lhm", create_if_missing=True)  # shared with spin360_app


def _link_models() -> None:
    import os

    os.chdir(REPO)
    os.makedirs(f"{VOL_DIR}/pretrained_models", exist_ok=True)
    if not os.path.exists("pretrained_models"):
        os.symlink(f"{VOL_DIR}/pretrained_models", "pretrained_models")


@app.function(volumes={"/vol": volume}, cpu=2, memory=8192, timeout=3600)
def download_weights() -> str:
    """CPU: LHM++ prior models (body model, pose estimator ...) and the model weights (ModelScope)."""
    import os
    import sys

    _link_models()
    sys.path.insert(0, REPO)
    from core.utils.model_download_utils import AutoModelQuery
    from modelscope import snapshot_download

    AutoModelQuery(save_dir="./pretrained_models").download_all_prior_models()
    path = snapshot_download(model_id=f"Damo_XR_Lab/{MODEL}", cache_dir="./pretrained_models")
    volume.commit()
    top = sorted(os.listdir("pretrained_models"))
    return f"model at {path}\npretrained_models: {top}"


def prepare_views(pictures: list[tuple[str, bytes]], out_dir: str) -> list[str]:
    """Each try-on picture like LHM++'s examples: person cut out (rembg) on white, cropped to the
    person, padded to 3:5 and resized to 504 x 840. Saved as 0_front, 1_right ... (front first: the
    body-shape estimate uses the first picture)."""
    import os

    import numpy as np
    from PIL import Image
    from rembg import remove

    os.makedirs(out_dir, exist_ok=True)
    paths = []
    for i, (angle, data) in enumerate(pictures):
        rgb = Image.open(io.BytesIO(data)).convert("RGB")
        alpha = np.asarray(remove(rgb))[..., 3].astype(np.float32) / 255.0
        arr = np.asarray(rgb).astype(np.float32)
        arr = arr * alpha[..., None] + 255.0 * (1 - alpha[..., None])
        ys, xs = np.where(alpha > 0.5)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        pad = int(0.04 * (y1 - y0))
        y0, y1 = max(0, y0 - pad), min(arr.shape[0], y1 + pad)
        x0, x1 = max(0, x0 - pad), min(arr.shape[1], x1 + pad)
        crop = arr[y0:y1, x0:x1]
        h, w = crop.shape[:2]
        tw, th = (int(round(h * 3 / 5)), h) if w * 5 < h * 3 else (w, int(round(w * 5 / 3)))
        canvas = np.full((th, tw, 3), 255.0, dtype=np.float32)
        oy, ox = (th - h) // 2, (tw - w) // 2
        canvas[oy:oy + h, ox:ox + w] = crop
        out = Image.fromarray(canvas.clip(0, 255).astype(np.uint8)).resize((504, 840), Image.LANCZOS)
        path = f"{out_dir}/{i}_{angle}.png"
        out.save(path)
        paths.append(path)
    return paths


def a_pose_json(path: str) -> None:
    """One SMPL-X frame: standing, arms down (shoulders +-70 degrees), facing the body's own +z."""
    body = [[0.0, 0.0, 0.0] for _ in range(21)]
    body[15] = [0.0, 0.0, -1.22]
    body[16] = [0.0, 0.0, 1.22]
    body[17] = [0.0, -0.15, 0.0]
    body[18] = [0.0, 0.15, 0.0]
    frame = {
        "betas": [0.0] * 10, "root_pose": [0.0] * 3, "body_pose": body,
        "jaw_pose": [0.0] * 3, "leye_pose": [0.0] * 3, "reye_pose": [0.0] * 3,
        "lhand_pose": [[0.0] * 3] * 15, "rhand_pose": [[0.0] * 3] * 15, "trans": [0.0] * 3,
        "expr": [0.0] * 100, "focal": [1000.0, 1000.0], "princpt": [252.0, 420.0], "img_size_wh": [504, 840],
    }
    with open(path, "w") as fh:
        json.dump(frame, fh)


def render_turn(ply_path: str, n_frames: int = 36, width: int = 768, height: int = 1280) -> list[bytes]:
    """The Gaussian person turned 360 degrees in front of a still camera (gsplat), white background.
    SMPL-X stands y-up facing +z; the camera circles the vertical axis through the body's centre."""
    import numpy as np
    import torch
    from gsplat import rasterization
    from PIL import Image
    from plyfile import PlyData

    v = PlyData.read(ply_path)["vertex"].data
    xyz = np.stack([v["x"], v["y"], v["z"]], 1)
    dc = np.stack([v["f_dc_0"], v["f_dc_1"], v["f_dc_2"]], 1)
    rgb = np.clip(dc * 0.28209479177387814 + 0.5, 0, 1)
    opa = 1 / (1 + np.exp(-v["opacity"]))
    scales = np.exp(np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], 1))
    quats = np.stack([v["rot_0"], v["rot_1"], v["rot_2"], v["rot_3"]], 1)
    quats = quats / np.linalg.norm(quats, axis=1, keepdims=True)
    dev = "cuda"
    t = lambda a: torch.tensor(a, dtype=torch.float32, device=dev)  # noqa: E731

    lo, hi = np.percentile(xyz, 0.5, axis=0), np.percentile(xyz, 99.5, axis=0)
    centre = (lo + hi) / 2
    tall = float(hi[1] - lo[1])
    dist = 3.0
    focal = 0.82 * height * dist / tall  # the person fills about 82 % of the height
    K = t([[focal, 0, width / 2], [0, focal, height / 2], [0, 0, 1]])
    frames = []
    for k in range(n_frames):
        a = 2 * math.pi * k / n_frames
        eye = centre + dist * np.array([math.sin(a), 0.0, math.cos(a)])
        fwd = centre - eye
        fwd /= np.linalg.norm(fwd)
        up = np.array([0.0, 1.0, 0.0])
        right = np.cross(fwd, up)
        right /= np.linalg.norm(right)
        down = np.cross(fwd, right)
        R = np.stack([right, down, fwd])  # world -> camera rows (OpenCV: x right, y down, z forward)
        view = np.eye(4)
        view[:3, :3] = R
        view[:3, 3] = -R @ eye
        img, _, _ = rasterization(t(xyz), t(quats), t(scales), t(opa), t(rgb), t(view)[None], K[None],
                                  width, height, backgrounds=t([[1.0, 1.0, 1.0]]))
        out = (img[0].clamp(0, 1).cpu().numpy() * 255).astype(np.uint8)
        buf = io.BytesIO()
        Image.fromarray(out).save(buf, "JPEG", quality=92)
        frames.append(buf.getvalue())
    return frames


@app.function(volumes={"/vol": volume}, cpu=4, memory=16384, timeout=1800)
def dry_run(pictures: list[tuple[str, bytes]]) -> str:
    """CPU rehearsal: the four pictures are prepared, the export script and gsplat import, the
    weights are where the script looks."""
    import glob
    import os
    import subprocess

    _link_models()
    paths = prepare_views(pictures, "/tmp/views")
    report = [f"prepared {os.path.basename(p)}" for p in paths]
    code = ("import sys; sys.path.insert(0,'.'); import scripts.inference.to_gs_ply as m;"
            "import gsplat, plyfile; print('IMPORT OK', m.MODEL_CONFIG['" + MODEL + "'])")
    run = subprocess.run(["python", "-c", code], capture_output=True, text=True)
    report.append((run.stdout + run.stderr)[-2500:])
    report.append("weights: " + str(sorted(os.listdir(MODEL_DIR)) if os.path.isdir(MODEL_DIR) else "MISSING"))
    for need in ["human_model_files/pose_estimate/multiHMR_896_L.pt", "voxel_grid/cano_1_volume.npz",
                 "voxel_grid/human_prior_constrain.npz", "arcface_resnet18.pth", "human_model_files/smplx",
                 "dense_sample_points"]:
        report.append(("OK      " if os.path.exists(f"pretrained_models/{need}") else "MISSING ") + need)
    report.append("dinov2 cache: " + str(glob.glob("/vol/torch/hub/checkpoints/dinov2*")))
    report.append("prior: " + str(sorted(os.listdir("pretrained_models"))))
    volume.commit()
    return "\n".join(report)


@app.function(gpu="L40S", volumes={"/vol": volume}, memory=32768, timeout=2400)
def spin(pictures: list[tuple[str, bytes]], n_frames: int = 36) -> dict:
    """One GPU run: 4 pictures -> 3D person (LHM++) -> n_frames turntable frames + mp4."""
    import os
    import subprocess

    import imageio.v2 as imageio
    import numpy as np
    from PIL import Image

    _link_models()
    prepare_views(pictures, "/tmp/views")
    os.makedirs("/tmp/pose/smplx_params", exist_ok=True)
    a_pose_json("/tmp/pose/smplx_params/00000.json")
    cmd = ["python", "scripts/inference/to_gs_ply.py", "--model_name", MODEL,
           "--model_path", MODEL_DIR, "--images_dir", "/tmp/views",
           "--pose_dir", "/tmp/pose/smplx_params/00000.json", "--ref_view", "4",
           "--output", "/tmp/out/person.ply", "--work_dir", "/tmp/work"]
    run = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": REPO})
    log = (run.stdout + run.stderr)[-6000:]
    if not os.path.exists("/tmp/out/person.ply"):
        return {"ok": False, "log": log}
    frames = render_turn("/tmp/out/person.ply", n_frames)
    buf = io.BytesIO()
    imageio.mimwrite(buf, [np.asarray(Image.open(io.BytesIO(f))) for f in frames], format="mp4", fps=12)
    raw = Path("/tmp/work/raw.png").read_bytes() if os.path.exists("/tmp/work/raw.png") else None
    return {"ok": True, "frames": frames, "mp4": buf.getvalue(), "raw": raw, "log": log[-1500:]}


def _pictures(folder: str) -> list[tuple[str, bytes]]:
    base = Path(folder)
    return [(a, (base / f"result_{a}.jpg").read_bytes()) for a in ANGLES]


@app.local_entrypoint()
def setup() -> None:
    print(download_weights.remote())


@app.local_entrypoint()
def rehearse(folder: str) -> None:
    print(dry_run.remote(_pictures(folder)))


@app.local_entrypoint()
def main(folder: str, frames: int = 36) -> None:
    from PIL import Image

    out = (Path(__file__).resolve().parents[3] / "datasets" / "tryon-test-kit" / "spin360mv-2026-11-29"
           / Path(folder).name)
    out.mkdir(parents=True, exist_ok=True)
    r = spin.remote(_pictures(folder), frames)
    (out / "log.txt").write_text(r["log"], encoding="utf-8")
    if not r["ok"]:
        print(f"NO RESULT - see {out / 'log.txt'}")
        return
    (out / "turn.mp4").write_bytes(r["mp4"])
    if r.get("raw"):
        (out / "inputs.png").write_bytes(r["raw"])
    ims = []
    for i, f in enumerate(r["frames"]):
        (out / f"frame_{i:02d}.jpg").write_bytes(f)
        ims.append(Image.open(io.BytesIO(f)).convert("RGB"))
    pick, cols, tw, th = ims[::3], 6, 192, 320
    sheet = Image.new("RGB", (cols * tw, math.ceil(len(pick) / cols) * th), "white")
    for j, im in enumerate(pick):
        sheet.paste(im.resize((tw, th)), ((j % cols) * tw, (j // cols) * th))
    sheet.save(out / "sheet.jpg", quality=88)
    print(f"{len(ims)} frames -> {out}")
