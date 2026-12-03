"""360 turn with PSHuman: TEST app (2 Dec 2026, the user: "the 360 try-on is very bad and poor ... make it
more realistic, as a 3D avatar of the user rotates"; chose "test PSHuman + HumanNOVA, keep the best").

PSHuman (CVPR 2025, github.com/pengHTYX/PSHuman, code MIT; model pengHTYX/PSHuman_Unclip_768_6views)
draws the person from 6 more sides with a multi-view diffusion model (face at a higher scale), then
fits a textured 3D mesh to those views and renders a 360 video. One photo in. Over 40 GB of GPU
memory, so an A100-80GB. The package set and the SMPL-X files are the ones of the working Hugging
Face demo (fffiloni/PSHuman, fffiloni/PSHuman-SMPL-related), on its own Python 3.10 / torch 2.1 image.
(HumanNOVA, the other candidate, has no licence file and needs a file from the MPI site that needs a
login: not built.)

    modal run services/tryon/pshuman_app.py::setup                      # CPU: weights into the Volume, once
    modal run services/tryon/pshuman_app.py::main --photos a.jpg,b.jpg   # GPU: one generation per photo

Results go to datasets/tryon-test-kit/spin360-compare-2026-12-02/pshuman_<photo name>/ (mp4, mesh,
36 frames, contact sheet).
"""

from __future__ import annotations

import io
from pathlib import Path

import modal

APP_NAME = "smartfit-pshuman"  # deployed (2 Dec 2026): the app's 3D view
SPACE = "https://huggingface.co/spaces/fffiloni/PSHuman"
VOL_DIR = "/vol/pshuman"
SKIP = ("spaces", "torch", "torchvision", "torchaudio", "gradio", "ort-nightly-gpu")

image = (
    # Modal runs Python 3.11+ only (3.10, the demo's, is refused): the same torch 2.1.0 / CUDA 12.1, and the
    # 3.11 builds of the same kaolin, torch-scatter and pytorch3d versions
    modal.Image.from_registry("nvidia/cuda:12.1.1-devel-ubuntu22.04", add_python="3.11")
    # tzdata asks for a time zone and waits for ever without these (the first build hung there)
    .env({"DEBIAN_FRONTEND": "noninteractive", "TZ": "Etc/UTC"})
    .apt_install("git", "git-lfs", "ffmpeg", "libgl1", "libglib2.0-0", "libegl1", "libgles2", "build-essential",
                 "ninja-build")
    .pip_install("torch==2.1.0", "torchvision==0.16.0", index_url="https://download.pytorch.org/whl/cu121")
    .run_commands(
        # with its large-file (LFS) data: the prompt embeddings in mvdiffusion/data are LFS files (a clone
        # without them left pointers and the first GPU run failed, 2 Dec 2026); the demo videos are skipped
        f"git lfs install && GIT_LFS_SKIP_SMUDGE=1 git clone {SPACE} /root/PSHuman && cd /root/PSHuman && "
        "git lfs pull --include 'mvdiffusion/**,lib/**,configs/**,core/**,*.pt,*.npy,*.pkl,*.json' "
        "&& python -c \"import torch; torch.load('mvdiffusion/data/fixed_prompt_embeds_7view/normal_embeds.pt'); "
        "print('LFS data OK')\"",
        # the demo's own pins, minus torch (above), the Space runtime and the web UI; its Python 3.10 wheels
        # swapped for the 3.11 builds of the same versions
        "cd /root/PSHuman && sed -e 's/#.*//' -e 's/cp310-cp310/cp311-cp311/g' requirements.txt "
        "| grep -v -i -E '^[[:space:]]*$' "
        "| grep -v -i -E '^(" + "|".join(SKIP) + ")([=<> ]|$)' > /root/req.txt && cat /root/req.txt | wc -l",
        "pip install --no-cache-dir -r /root/req.txt",
        # torch 2.1's extension builder (nvdiffrast) imports pkg_resources: gone from new setuptools
        "pip install --no-cache-dir 'setuptools<70'",
    )
    # Modal's Python was built with clang; nvdiffrast compiles its CUDA plugin at first use: use gcc
    .env({"TORCH_CUDA_ARCH_LIST": "8.0;8.6;8.9;9.0", "U2NET_HOME": f"{VOL_DIR}/u2net", "HF_HOME": f"{VOL_DIR}/hf",
          "CC": "gcc", "CXX": "g++"})
)

app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("smartfit-pshuman", create_if_missing=True)


@app.function(volumes={"/vol": volume}, cpu=2, memory=8192, timeout=3600)
def download_weights() -> str:
    from huggingface_hub import snapshot_download

    snapshot_download(repo_id="pengHTYX/PSHuman_Unclip_768_6views", local_dir=f"{VOL_DIR}/ckpts")
    snapshot_download(repo_id="fffiloni/PSHuman-SMPL-related", local_dir=f"{VOL_DIR}/smpl_related")
    from rembg import new_session

    new_session("u2net")  # the cut-out model, into the Volume
    volume.commit()
    return "weights ready"


def _link_weights() -> None:
    import os

    for name in ("ckpts", "smpl_related"):
        dst = f"/root/PSHuman/{name}"
        if not os.path.exists(dst):
            os.symlink(f"{VOL_DIR}/{name}", dst)


@app.function(volumes={"/vol": volume}, cpu=4, memory=16384, timeout=900)
def rehearse() -> str:
    """CPU: every import the GPU run needs, so a broken image fails here and not on a GPU."""
    import subprocess

    _link_weights()
    code = ("import torch, kaolin, nvdiffrast.torch, pytorch3d, torch_scatter, diffusers, rembg, trimesh, "
            "pymeshlab, open3d; print('IMPORTS OK', torch.__version__, kaolin.__version__)")
    out = subprocess.run(["python", "-c", code], cwd="/root/PSHuman", capture_output=True, text=True)
    return (out.stdout + out.stderr)[-3000:]


def turn_frames(mp4_path: str, n_frames: int = 36, size: tuple[int, int] = (600, 1000)) -> list[bytes]:
    """PSHuman's turn video (colour | normals side by side, 61 frames, 512 px) -> `n_frames` JPEGs, frame 0
    facing the camera, every one cropped to the SAME portrait box around the person (the app's viewer is
    3:5 and fills it: square frames lost the sides, and a box per frame would make the person jump)."""
    import cv2
    import numpy as np

    cap, video = cv2.VideoCapture(mp4_path), []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        video.append(np.ascontiguousarray(f[:, : f.shape[1] // 2, ::-1]))
    if not video:
        return []
    picks = [video[round(i * len(video) / n_frames) % len(video)] for i in range(n_frames)]
    person = np.zeros(picks[0].shape[:2], bool)
    for f in picks:
        person |= f.min(axis=2) < 245
    ys, xs = np.nonzero(person)
    if not len(ys):
        return []
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    h = (y1 - y0) * 1.06
    w = max((x1 - x0) * 1.06, h * size[0] / size[1])
    h = w * size[1] / size[0]
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    out = []
    for f in picks:
        canvas = np.full((round(h), round(w), 3), 255, np.uint8)  # white beyond the video's edge
        top, left = round(cy - h / 2), round(cx - w / 2)
        sy0, sx0 = max(0, top), max(0, left)
        sy1, sx1 = min(f.shape[0], top + canvas.shape[0]), min(f.shape[1], left + canvas.shape[1])
        canvas[sy0 - top:sy1 - top, sx0 - left:sx1 - left] = f[sy0:sy1, sx0:sx1]
        big = cv2.resize(canvas, size, interpolation=cv2.INTER_LANCZOS4)
        ok, buf = cv2.imencode(".jpg", np.ascontiguousarray(big[:, :, ::-1]), [cv2.IMWRITE_JPEG_QUALITY, 90])
        if ok:
            out.append(buf.tobytes())
    return out


@app.function(gpu="A100-80GB", volumes={"/vol": volume}, memory=65536, timeout=2400)
def spin(photos: list[tuple[str, bytes]], n_frames: int = 36, with_mesh: bool = False) -> list[dict]:
    """Each (name, try-on JPEG) -> {name, ok, frames: [JPEG] (n_frames, frame 0 facing the camera, 600x1000),
    mp4, mesh (.obj bytes, only `with_mesh`: ~20 MB), log}. The app's 3D view (spin3d.py) calls it as
    spin([("front", jpeg)], 36), like the LHM app it replaces."""
    import glob
    import shutil
    import subprocess
    import tempfile
    import time

    from PIL import Image
    from rembg import new_session, remove

    _link_weights()
    session = new_session("u2net")
    results = []
    for name, jpeg in photos:
        started = time.time()
        work = tempfile.mkdtemp()
        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
        img = img.transpose(Image.FLIP_LEFT_RIGHT)  # as the working demo does (its reconstruction mirrors)
        remove(img, session=session).save(f"{work}/{name}.png")
        shutil.rmtree("/root/PSHuman/out", ignore_errors=True)
        cmd = ["python", "inference.py", "--config", "configs/inference-768-6view.yaml",
               f"pretrained_model_name_or_path={VOL_DIR}/ckpts", "validation_dataset.crop_size=740",
               "with_smpl=false", f"validation_dataset.root_dir={work}", "seed=600", "num_views=7",
               "save_mode=rgb"]
        run = subprocess.run(cmd, cwd="/root/PSHuman", capture_output=True, text=True)
        log = (run.stdout + run.stderr)[-4000:]
        videos = glob.glob(f"/root/PSHuman/out/{name}/*.mp4")
        meshes = sorted(glob.glob(f"/root/PSHuman/out/{name}/result_clr*.obj")) or sorted(
            glob.glob(f"/root/PSHuman/out/{name}/*.obj"))
        if run.returncode != 0 or not videos:
            results.append({"name": name, "ok": False, "frames": [], "log": log})
            continue
        mp4 = open(videos[0], "rb").read()
        try:
            frames = turn_frames(videos[0], n_frames)
        except Exception as exc:  # noqa: BLE001 - the video still comes back
            frames, log = [], log + f" | frames not cut: {exc!r}"
        results.append({"name": name, "ok": bool(frames), "frames": frames, "mp4": mp4,
                        "mesh": open(meshes[0], "rb").read() if meshes and with_mesh else b"",
                        "seconds": round(time.time() - started, 1), "log": log[-1500:]})
    return results


@app.local_entrypoint()
def setup() -> None:
    print(download_weights.remote())
    print(rehearse.remote())


@app.local_entrypoint()
def main(photos: str, frames: int = 36) -> None:
    from PIL import Image

    out_root = Path(__file__).resolve().parents[3] / "datasets" / "tryon-test-kit" / "spin360-compare-2026-12-02"
    items = [(Path(p).stem, Path(p).read_bytes()) for p in photos.split(",") if p]
    for r in spin.remote(items, frames, True):
        folder = out_root / f"pshuman_{r['name']}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "log.txt").write_text(r.get("log", ""), encoding="utf-8")
        if r.get("mp4"):
            (folder / "turn.mp4").write_bytes(r["mp4"])
        if not r["ok"]:
            print(r["name"], "FAILED; see", folder / "log.txt")
            continue
        if r.get("mesh"):
            (folder / "mesh.obj").write_bytes(r["mesh"])
        tiles = []
        for i, f in enumerate(r["frames"]):
            (folder / f"{i:02d}.jpg").write_bytes(f)
            if i % 3 == 0:
                tiles.append(Image.open(io.BytesIO(f)).convert("RGB").resize((180, 300)))
        if tiles:
            sheet = Image.new("RGB", (180 * 6, 300 * ((len(tiles) + 5) // 6)), "white")
            for k, t in enumerate(tiles):
                sheet.paste(t, ((k % 6) * 180, (k // 6) * 300))
            sheet.save(folder / "sheet.jpg", quality=88)
        print(r["name"], "ok in", r.get("seconds"), "s ->", folder)
