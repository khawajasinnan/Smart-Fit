"""360 turn from ONE photo: TEST app (29 Nov 2026, user: "yes on 360").

The user wants the person in their own try-on picture turned all the way round, like a shop dummy,
without taking 4 photos. This builds a 3D model of the person from the single finished try-on picture
with LHM (Alibaba, ICCV 2025: github.com/aigc3d/LHM, code Apache-2.0, WEIGHTS CC BY-NC 4.0 =
research / FYP use only, like IDM-VTON), stands it in a relaxed pose (arms down) and turns it
in front of a still camera, 10 degrees a frame.

Honest limits (what the test is for): the back and sides are INVENTED by the model (it never saw
them); LHM renders at about 1024 px, so it is softer than the try-on photo; loose dupattas, open
hair and long kameez hems are hard for it.

Test only: deploy is NOT needed, every call is a `modal run` (one GPU run each):

    modal run services/tryon/spin360_app.py::setup                     # CPU: weights into the Volume, once
    modal run services/tryon/spin360_app.py::main --photos a.jpg,b.jpg  # GPU: one run for all photos

Results go to datasets/tryon-test-kit/spin360-2026-11-29/<photo name>/ (frames, mp4, contact sheet).
"""

from __future__ import annotations

import io
import json
import math
from pathlib import Path

import modal

APP_NAME = "smartfit-spin360-test"
LHM_COMMIT = "4f88aaeb3629249fbbddb4d0784a06962d9e1338"  # aigc3d/LHM main, read 29 Nov 2026
MODEL = "LHM-1B"
VOL_DIR = "/vol/lhm"
CUDA_ARCHS = "8.0;8.6;8.9"  # A100, A10G, L40S

image = (
    # Python 3.11: Modal's image builder no longer offers 3.10 (LHM was tested on 3.10); the pins
    # with no 3.11 build are moved to the nearest that has one (numpy 1.23.5, matplotlib 3.7.5)
    modal.Image.from_registry("nvidia/cuda:12.1.1-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "wget", "ffmpeg", "libgl1", "libglib2.0-0", "build-essential", "ninja-build")
    .pip_install("torch==2.3.0", "torchvision==0.18.0", "torchaudio==2.3.0",
                 index_url="https://download.pytorch.org/whl/cu121")
    .pip_install("xformers==0.0.26.post1", index_url="https://download.pytorch.org/whl/cu121")
    .run_commands(
        "git clone https://github.com/aigc3d/LHM.git /root/LHM",
        f"cd /root/LHM && git checkout {LHM_COMMIT}",
        "cd /root/LHM && sed -i -e 's/^numpy==1.23.0/numpy==1.23.5/' -e 's/^matplotlib==3.5.3/matplotlib==3.7.5/' "
        "-e '/^chumpy/d' requirements.txt",
        "pip install setuptools==74.0.0 wheel numpy==1.23.5 && pip install --no-build-isolation chumpy",
        "cd /root/LHM && pip install -r requirements.txt",
        "pip uninstall basicsr -y && pip install git+https://github.com/XPixelGroup/BasicSR",
        "pip install modelscope scipy",
    )
    # Modal's Python was built with clang, so torch's extension builder asks for clang++: use gcc
    .env({"TORCH_CUDA_ARCH_LIST": CUDA_ARCHS, "FORCE_CUDA": "1", "MAX_JOBS": "4", "CC": "gcc", "CXX": "g++"})
    .run_commands(
        "pip install fvcore iopath && "
        "pip install --no-build-isolation 'git+https://github.com/facebookresearch/pytorch3d.git@v0.7.7'",
        "pip install --no-build-isolation git+https://github.com/ashawkey/diff-gaussian-rasterization/",
        "pip install --no-build-isolation git+https://github.com/camenduru/simple-knn/",
        # SAM2 (better person cut-out); without it LHM falls back to rembg by itself
        "SAM2_BUILD_CUDA=0 pip install --no-deps --no-build-isolation git+https://github.com/hitsz-zuoqi/sam2/ "
        "&& pip install hydra-core iopath || echo 'sam2 skipped: rembg is used'",
    )
    # chumpy (reads the body-model files) uses inspect.getargspec, gone in Python 3.11
    .run_commands("sed -i 's/inspect.getargspec(/inspect.getfullargspec(/' "
                  "/usr/local/lib/python3.11/site-packages/chumpy/ch.py")
    # LHM bug: when SAM2 imports but has no weights it falls back to rembg's remove(), which it
    # only imports when SAM2 is missing; import it always
    .run_commands("sed -i '1i from rembg import remove' /root/LHM/LHM/runners/infer/human_lrm.py",
                  "pip install onnxruntime==1.18.1")  # rembg needs it; LHM's requirements leave it out
    .env({"U2NET_HOME": "/vol/u2net"})  # rembg's cut-out model, downloaded once into the Volume
)

image = image.env({"TORCH_HOME": "/vol/torch"})  # torch.hub downloads (DINOv2) stay in the Volume
app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("smartfit-lhm", create_if_missing=True)


@app.function(volumes={"/vol": volume}, cpu=2, memory=8192, timeout=3600)
def download_weights() -> str:
    """CPU only: LHM's prior models (body model, face detector, SAM2 ...) and the LHM-1B weights."""
    import os
    import sys

    os.makedirs(VOL_DIR, exist_ok=True)
    os.chdir(VOL_DIR)
    sys.path.insert(0, "/root/LHM")
    from huggingface_hub import snapshot_download
    from LHM.utils.download_utils import download_extract_tar_from_url, download_from_url
    from LHM.utils.model_card import HuggingFace_MODEL_CARD, MODEL_CARD

    if not os.path.exists("pretrained_models/human_model_files"):
        download_extract_tar_from_url(MODEL_CARD["prior_model"], "./")
    if not os.path.exists("pretrained_models/dense_sample_points/1_20000.ply"):
        download_from_url("https://virutalbuy-public.oss-cn-hangzhou.aliyuncs.com/share/aigc3d/data/LHM/1_20000.ply",
                          "./pretrained_models/dense_sample_points/")
    if not os.path.exists("pretrained_models/arcface_resnet18.pth"):  # the face model the 1B model loads
        download_from_url("https://virutalbuy-public.oss-cn-hangzhou.aliyuncs.com/share/aigc3d/data/LHM/"
                          "arcface_resnet18.pth", "./pretrained_models/")
    if not os.path.exists("pretrained_models/RealESRGAN_x4plus.pth"):  # its sharpening pass
        download_from_url("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth",
                          "./pretrained_models/")
    # the 1B model's fine encoder: Meta Sapiens 1B (CC BY-NC 4.0, like the LHM weights)
    from huggingface_hub import hf_hub_download

    sap_dir = "pretrained_models/sapiens/pretrained/checkpoints/sapiens_1b"
    if not os.path.exists(f"{sap_dir}/sapiens_1b_epoch_173_torchscript.pt2"):
        hf_hub_download("facebook/sapiens-pretrain-1b-torchscript", "sapiens_1b_epoch_173_torchscript.pt2",
                        local_dir=sap_dir)
    # its coarse encoder: DINOv2 ViT-L/14 with registers, kept in the Volume (TORCH_HOME) for every run
    import torch

    torch.hub.load_state_dict_from_url(
        "https://dl.fbaipublicfiles.com/dinov2/dinov2_vitl14/dinov2_vitl14_reg4_pretrain.pth", map_location="cpu")
    snapshot_download(repo_id=HuggingFace_MODEL_CARD[MODEL], cache_dir="./pretrained_models/huggingface")
    volume.commit()
    # every file the inference path opens by name (read from the LHM code, 29 Nov 2026)
    needed = [
        "human_model_files/pose_estimate/multiHMR_896_L.pt",
        "human_model_files/smplx/MANO_SMPLX_vertex_ids.pkl",
        "human_model_files/flame/2019/generic_model.pkl",
        "voxel_grid/human_prior_constrain.npz",
        "gagatracker/vgghead/vgg_heads_l.trcd",
        "dense_sample_points/1_20000.ply",
        "arcface_resnet18.pth",
        "RealESRGAN_x4plus.pth",
        "sapiens/pretrained/checkpoints/sapiens_1b/sapiens_1b_epoch_173_torchscript.pt2",
    ]
    report = [f"{'OK  ' if os.path.exists('pretrained_models/' + n) else 'MISSING'} {n}" for n in needed]
    return "\n".join(report)


def turntable_frames(n_frames: int) -> list[dict]:
    """SMPL-X parameters for a relaxed standing pose turned 360 degrees in front of a still camera.

    LHM's camera is fixed at the origin (OpenCV: x right, y down, z forward). The body model stands
    y-up facing +z, so it is flipped 180 degrees about x to stand upright facing the camera, then
    turned about the vertical axis. Arms come down from the T-pose (shoulders +-70 degrees)."""
    import numpy as np
    from scipy.spatial.transform import Rotation as R

    w, h = 576, 960  # 3:5, like LHM's own renders
    dist = 5.0
    focal = 0.65 * h * dist / 1.75  # a 1.75 m person fills about 65 % of the height
    body = np.zeros((21, 3))
    body[15] = [0, 0, -1.22]  # left shoulder down
    body[16] = [0, 0, 1.22]  # right shoulder down
    body[17] = [0, -0.15, 0]  # elbows a little bent
    body[18] = [0, 0.15, 0]
    frames = []
    for k in range(n_frames):
        turn = R.from_euler("y", 360.0 * k / n_frames, degrees=True)
        root = (turn * R.from_euler("x", 180, degrees=True)).as_rotvec()
        frames.append({
            "betas": [0.0] * 10,
            "root_pose": root.tolist(),
            "body_pose": body.tolist(),
            "jaw_pose": [0.0] * 3, "leye_pose": [0.0] * 3, "reye_pose": [0.0] * 3,
            "lhand_pose": [[0.0] * 3] * 15, "rhand_pose": [[0.0] * 3] * 15,
            "trans": [0.0, 0.25, dist],
            "focal": [focal, focal], "princpt": [w / 2, h / 2], "img_size_wh": [w, h],
        })
    return frames


@app.function(gpu="L40S", volumes={"/vol": volume}, memory=32768, timeout=2400)
def spin(photos: list[tuple[str, bytes]], n_frames: int = 36) -> list[dict]:
    """One GPU run: each photo -> 3D person (LHM) -> n_frames turntable frames (JPEG) + mp4."""
    import glob
    import os
    import subprocess

    import imageio.v2 as imageio
    from PIL import Image

    os.chdir("/root/LHM")
    if not os.path.exists("pretrained_models"):
        os.symlink(f"{VOL_DIR}/pretrained_models", "pretrained_models")
    motion_dir = "/tmp/spin/turntable/smplx_params"
    os.makedirs(motion_dir, exist_ok=True)
    for i, f in enumerate(turntable_frames(n_frames)):
        with open(f"{motion_dir}/{i:05d}.json", "w") as fh:
            json.dump(f, fh)

    results = []
    for name, data in photos:
        in_dir = f"/tmp/spin/in_{name}"
        os.makedirs(in_dir, exist_ok=True)
        Image.open(io.BytesIO(data)).convert("RGB").save(f"{in_dir}/{name}.png")
        cmd = ["python", "-m", "LHM.launch", "infer.human_lrm", f"model_name={MODEL}",
               f"image_input={in_dir}/{name}.png", "export_video=True", f"motion_seqs_dir={motion_dir}/",
               "motion_img_dir=None", "vis_motion=false", "motion_img_need_mask=false",
               "render_fps=12", "motion_video_read_fps=12"]
        run = subprocess.run(cmd, capture_output=True, text=True)
        log = (run.stdout + run.stderr)[-6000:]
        videos = glob.glob(f"exps/videos/**/{name}.mp4", recursive=True)
        if not videos:
            results.append({"name": name, "ok": False, "log": log})
            continue
        frames = []
        for frame in imageio.mimread(videos[0], memtest=False):
            buf = io.BytesIO()
            Image.fromarray(frame).save(buf, "JPEG", quality=92)
            frames.append(buf.getvalue())
        refer = glob.glob(f"exps/images/**/refer_{name}.png", recursive=True)
        results.append({"name": name, "ok": True, "frames": frames, "mp4": Path(videos[0]).read_bytes(),
                        "refer": Path(refer[0]).read_bytes() if refer else None, "log": log[-1500:]})
    return results


@app.function(volumes={"/vol": volume}, cpu=4, memory=8192, timeout=900)
def dry_cutout(photo: bytes) -> str:
    """CPU rehearsal of the first GPU step: the runner module imports and rembg cuts the person out."""
    import os
    import subprocess

    os.chdir("/root/LHM")
    with open("/tmp/p.jpg", "wb") as fh:
        fh.write(photo)
    motion_dir = "/tmp/turn/smplx_params"
    os.makedirs(motion_dir, exist_ok=True)
    for i, f in enumerate(turntable_frames(36)):
        with open(f"{motion_dir}/{i:05d}.json", "w") as fh:
            json.dump(f, fh)
    code = ("import cv2, LHM.runners.infer.human_lrm as h; img=cv2.imread('/tmp/p.jpg');"
            "m=h.remove(img)[...,3]; print('CUTOUT OK', img.shape, 'person share', round((m>127).mean(),3));"
            "s=h.prepare_motion_seqs('/tmp/turn/smplx_params/', None, save_root='/tmp/t', fps=12, bg_color=1.0,"
            " aspect_standard=5/3, enlarge_ratio=[1.0,1,0], render_image_res=1024, multiply=16, need_mask=False,"
            " vis_motion=False);"
            "print('MOTION OK', len(s['motion_seqs']), {k: tuple(v.shape) for k, v in s['smplx_params'].items()},"
            " tuple(s['render_intrs'].shape))")
    run = subprocess.run(["python", "-c", code], capture_output=True, text=True)
    volume.commit()  # keep rembg's model
    return (run.stdout + run.stderr)[-3000:]


@app.function(volumes={"/vol": volume}, cpu=4, memory=49152, timeout=1800)
def dry_build() -> str:
    """CPU rehearsal (no GPU run): builds LHM's whole inferrer the way the GPU run does, so a
    missing file or package shows up here and not on the GPU."""
    import os
    import subprocess

    os.chdir("/root/LHM")
    if not os.path.exists("pretrained_models"):
        os.symlink(f"{VOL_DIR}/pretrained_models", "pretrained_models")
    code = ("import sys; sys.argv=['x','infer.human_lrm','model_name=" + MODEL + "'];"
            "from LHM.runners import REGISTRY_RUNNERS; import LHM.runners.infer.human_lrm;"
            "r=REGISTRY_RUNNERS['infer.human_lrm'](); print('BUILD OK', type(r.model).__name__)")
    run = subprocess.run(["python", "-c", code], capture_output=True, text=True)
    return (run.stdout + run.stderr)[-4000:]


@app.local_entrypoint()
def setup() -> None:
    print(download_weights.remote())


@app.local_entrypoint()
def rehearse(photo: str = "") -> None:
    if photo:
        print(dry_cutout.remote(Path(photo).read_bytes()))
    else:
        print(dry_build.remote())


@app.local_entrypoint()
def main(photos: str, frames: int = 36) -> None:
    from PIL import Image

    out_root = Path(__file__).resolve().parents[3] / "datasets" / "tryon-test-kit" / "spin360-2026-11-29"
    items = [(Path(p).stem, Path(p).read_bytes()) for p in photos.split(",") if p.strip()]
    for r in spin.remote(items, frames):
        out = out_root / r["name"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "log.txt").write_text(r["log"], encoding="utf-8")
        if not r["ok"]:
            print(f"{r['name']}: NO VIDEO - see {out / 'log.txt'}")
            continue
        (out / "turn.mp4").write_bytes(r["mp4"])
        if r.get("refer"):
            (out / "refer.png").write_bytes(r["refer"])
        ims = []
        for i, f in enumerate(r["frames"]):
            (out / f"frame_{i:02d}.jpg").write_bytes(f)
            ims.append(Image.open(io.BytesIO(f)).convert("RGB"))
        # contact sheet: every 3rd frame (30 degrees apart)
        pick = ims[::3]
        cols = 6
        tw, th = 192, 320
        sheet = Image.new("RGB", (cols * tw, math.ceil(len(pick) / cols) * th), "white")
        for j, im in enumerate(pick):
            sheet.paste(im.resize((tw, th)), ((j % cols) * tw, (j // cols) * th))
        sheet.save(out / "sheet.jpg", quality=88)
        print(f"{r['name']}: {len(ims)} frames -> {out}")
