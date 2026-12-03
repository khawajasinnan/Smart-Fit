"""Stable-Hair (AAAI 2025, Apache-2.0 code; github.com/Xiaojiu-z/Stable-Hair) on a Modal GPU, to
compare with HairFastGAN on the same photos (24 Nov 2026, the user's choice: keep the better one).

    modal run backend/services/hairstyle/stablehair_app.py::show_probe        # its code and config (CPU)
    modal run backend/services/hairstyle/stablehair_app.py::download_weights  # once: SD 1.5 + Stable-Hair
    modal run backend/services/hairstyle/stablehair_app.py::compare --face face.jpg --style <id>,<id> --out dir

Weights: the authors' Google Drive folder (stage 1 "bald" converter, stage 2 hair transfer; no licence
is stated for them) and Stable Diffusion 1.5 from its official Hugging Face mirror (the config's
"runwayml/stable-diffusion-v1-5" was taken down). It works on a square face crop at 512 x 512. The
reference hairstyles are HairFast's aligned reference photos (the same as the app's), read from that
app's Volume.
"""

from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

import modal

APP_NAME = "smartfit-stablehair"
REPO = "https://github.com/Xiaojiu-z/Stable-Hair.git"
REPO_COMMIT = "5d52249de8430a07a04a9f14a577925f26c422d7"  # pinned 24 Nov 2026
CODE = "/opt/stablehair"
WEIGHTS = "/weights"
SD15 = f"{WEIGHTS}/sd15"
SD15_REPO = "stable-diffusion-v1-5/stable-diffusion-v1-5"
STAGES = f"{WEIGHTS}/models"  # stage1/, stage2/
DRIVE_FOLDER = "https://drive.google.com/drive/folders/1E-8Udfw8S8IorCWhBgS4FajIbqlrWRbQ"  # from the README
HAIR_REFS = "/hairfast/refs"  # HairFast's aligned reference photos (smartfit-hairstyle-weights:/refs)
SIZE = 512

probe_image = modal.Image.debian_slim(python_version="3.11").apt_install("git").run_commands(
    f"git clone {REPO} {CODE} && git -C {CODE} checkout {REPO_COMMIT}")

MP = "/opt/mediapipe"
FACE_TASK = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
HAIR_TFLITE = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/hair_segmenter/float32/1/"
               "hair_segmenter.tflite")
LAMA = "/hairfast/lama/big-lama.safetensors"  # the same LaMa file the HairFast app uses
JPEG_QUALITY = 95
MAX_SIDE = 1600

image = (
    modal.Image.from_registry("nvidia/cuda:11.8.0-cudnn8-runtime-ubuntu22.04", add_python="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0", "curl")
    .pip_install("torch==2.2.2+cu118", "torchvision==0.17.2+cu118",
                 extra_index_url="https://download.pytorch.org/whl/cu118")
    .pip_install("transformers==4.45.2", "accelerate==1.0.1", "huggingface-hub==0.25.2", "omegaconf==2.3.0",
                 "safetensors==0.4.3", "einops==0.4.1", "numpy==1.26.4", "pillow==10.3.0", "scipy==1.13.0",
                 "opencv-python-headless==4.9.0.80", "gdown==5.2.0", "importlib_metadata==7.1.0",
                 "regex==2024.4.16", "requests==2.31.0", "filelock==3.9.0", "packaging==24.0", "tqdm==4.66.2")
    # numpy pinned again: mediapipe pulls NumPy 2, which torch 2.2 can't load (the container crash-looped)
    .pip_install("mediapipe==0.10.14", "numpy==1.26.4")
    .run_commands("pip install --no-deps spandrel==0.4.0")
    .run_commands(f"git clone {REPO} {CODE} && git -C {CODE} checkout {REPO_COMMIT}",
                  f"mkdir -p {MP} && curl -fsSL -o {MP}/face_landmarker.task {FACE_TASK} "
                  f"&& curl -fsSL -o {MP}/hair_segmenter.tflite {HAIR_TFLITE}")
    .env({"PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_TELEMETRY": "1"})
    # only the hair changes: pasted back onto the user's own photo, as for HairFast (paste_back.py)
    .add_local_file(Path(__file__).parent / "paste_back.py", "/opt/smartfit/paste_back.py")
)

volume = modal.Volume.from_name("smartfit-stablehair-weights", create_if_missing=True)
hair_volume = modal.Volume.from_name("smartfit-hairstyle-weights")
app = modal.App(APP_NAME, image=image)


@app.function(image=probe_image, timeout=300)
def probe() -> dict:
    """The repo's files, inference script and config (no GPU)."""
    import subprocess

    def read(p: str, limit: int = 12000) -> str:
        f = Path(CODE) / p
        return f.read_text(encoding="utf-8", errors="replace")[:limit] if f.exists() else "(missing)"

    files = subprocess.run(["bash", "-lc", f"cd {CODE} && git log -1 --format=%H && find . -path ./.git -prune -o "
                            "-type f -name '*.py' -print | grep -v diffusers/ | head -80"],
                           capture_output=True, text=True).stdout
    return {"files": files, "infer_full": read("infer_full.py"), "config": read("configs/hair_transfer.yaml"),
            "pipeline": read("utils/pipeline.py", 4000)}


@app.function(volumes={WEIGHTS: volume}, timeout=3 * 3600, cpu=4, memory=8192)
def download_weights() -> dict:
    """Stable Diffusion 1.5 (the parts the pipelines load) and the Stable-Hair stages, once."""
    import gdown
    from huggingface_hub import snapshot_download

    t0 = time.time()
    snapshot_download(SD15_REPO, local_dir=SD15, allow_patterns=[
        "model_index.json", "scheduler/*", "tokenizer/*", "feature_extractor/*", "text_encoder/config.json",
        "text_encoder/model.safetensors", "unet/config.json", "unet/diffusion_pytorch_model.safetensors",
        "vae/config.json", "vae/diffusion_pytorch_model.safetensors"])
    if not (Path(STAGES) / "stage2").exists():
        gdown.download_folder(DRIVE_FOLDER, output=STAGES, quiet=False, use_cookies=False)
    volume.commit()
    files = sorted(str(p.relative_to(WEIGHTS)) for p in Path(WEIGHTS).rglob("*") if p.is_file())
    return {"files": files[:80], "seconds": round(time.time() - t0)}


def _find(name: str) -> str:
    """A downloaded file by name anywhere under the stages folder (the Drive folder's own layout)."""
    hits = sorted(Path(STAGES).rglob(name))
    if not hits:
        raise FileNotFoundError(name)
    return str(hits[0])


@app.cls(gpu="A10G", volumes={WEIGHTS: volume, "/hairfast": hair_volume}, timeout=900, scaledown_window=120,
         max_containers=1)
class StableHair:
    @modal.enter()
    def load(self) -> None:
        os.chdir(CODE)
        sys.path.insert(0, CODE)  # the repo's own (modified) diffusers comes first
        import torch
        from diffusers import UniPCMultistepScheduler
        from diffusers.models import UNet2DConditionModel
        from ref_encoder.adapter import adapter_injection
        from ref_encoder.latent_controlnet import ControlNetModel
        from ref_encoder.reference_unet import ref_unet
        from utils.pipeline import StableHairPipeline
        from utils.pipeline_cn import StableDiffusionControlNetPipeline

        t0 = time.time()
        fp16, dev = torch.float16, "cuda"
        stage2 = Path(_find("pytorch_model_2.bin")).parent
        unet = UNet2DConditionModel.from_pretrained(SD15, subfolder="unet").to(dev)
        controlnet = ControlNetModel.from_unet(unet).to(dev)
        controlnet.load_state_dict(torch.load(stage2 / "pytorch_model_2.bin", map_location="cpu"), strict=False)
        controlnet.to(fp16)
        self.pipeline = StableHairPipeline.from_pretrained(SD15, controlnet=controlnet, safety_checker=None,
                                                           torch_dtype=fp16).to(dev)
        self.pipeline.scheduler = UniPCMultistepScheduler.from_config(self.pipeline.scheduler.config)
        self.hair_encoder = ref_unet.from_pretrained(SD15, subfolder="unet").to(dev)
        self.hair_encoder.load_state_dict(torch.load(stage2 / "pytorch_model.bin", map_location="cpu"), strict=False)
        self.hair_adapter = adapter_injection(self.pipeline.unet, device=dev, dtype=fp16, use_resampler=False)
        self.hair_adapter.load_state_dict(torch.load(stage2 / "pytorch_model_1.bin", map_location="cpu"), strict=False)
        bald = ControlNetModel.from_unet(unet).to(dev)
        stage1 = [p for p in Path(STAGES).rglob("pytorch_model.bin") if "stage1" in str(p)]
        bald.load_state_dict(torch.load(stage1[0], map_location="cpu"), strict=False)
        bald.to(fp16)
        del unet
        self.remove_hair = StableDiffusionControlNetPipeline.from_pretrained(
            SD15, controlnet=bald, safety_checker=None, torch_dtype=fp16)
        self.remove_hair.scheduler = UniPCMultistepScheduler.from_config(self.remove_hair.scheduler.config)
        self.remove_hair = self.remove_hair.to(dev)
        self.hair_encoder.to(fp16)
        self.hair_adapter.to(fp16)
        self.torch = torch

        import mediapipe as mp

        vision = mp.tasks.vision
        self.mp = mp
        self.landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=f"{MP}/face_landmarker.task"), num_faces=1))
        self.segmenter = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=f"{MP}/hair_segmenter.tflite"),
            output_confidence_masks=True, output_category_mask=False))
        sys.path.insert(0, "/opt/smartfit")
        import paste_back

        self.pb = paste_back
        self.lama = None
        try:
            if Path(LAMA).exists():
                from safetensors.torch import load_file
                from spandrel import ModelLoader

                self.lama = ModelLoader().load_from_state_dict(load_file(LAMA)).model.cuda().eval()
        except Exception as exc:  # noqa: BLE001 — Telea still rebuilds the background
            print(f"LaMa not loaded ({type(exc).__name__}: {exc}): Telea instead")
        print(f"Stable-Hair loaded in {time.time() - t0:.0f} s")

    @modal.method()
    def warm(self) -> str:
        return "ok"

    # ── the same render() as the HairFast app (services/hairstyle/gpu_client.py) ──

    def _points(self, rgb):
        """The 478 face-mesh points in pixels, or None."""
        import numpy as np

        res = self.landmarker.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
        if not res.face_landmarks:
            return None
        h, w = rgb.shape[:2]
        return np.array([(p.x * w, p.y * h) for p in res.face_landmarks[0]], dtype=np.float64)

    def _hair(self, rgb):
        import cv2
        import numpy as np

        rgba = cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2RGBA)
        res = self.segmenter.segment(self.mp.Image(image_format=self.mp.ImageFormat.SRGBA, data=rgba))
        m = res.confidence_masks[-1].numpy_view() if res.confidence_masks else np.zeros(rgb.shape[:2], np.float32)
        return np.asarray(m, np.float32).reshape(rgb.shape[:2])

    def _labels(self, rgb, points=None):
        """HairFast's label scheme (paste_back.py): 13 hair, 1 face, 0 the rest; from the hair segmenter
        and the face mesh's outline."""
        import cv2
        import numpy as np

        lab = np.zeros(rgb.shape[:2], np.uint8)
        points = self._points(rgb) if points is None else points
        if points is not None:
            oval = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152,
                    148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
            cv2.fillPoly(lab, [points[oval].round().astype(np.int32)], 1)
        lab[self._hair(rgb) > 0.5] = self.pb.HAIR
        return lab

    @staticmethod
    def _quad(pb, points):
        """The FFHQ square from face-mesh points (paste_back.ffhq_quad takes dlib's 68)."""
        import numpy as np

        lm = np.zeros((68, 2))
        lm[36:42] = points[[33, 7, 163, 144, 145, 153]]
        lm[42:48] = points[[263, 249, 390, 373, 374, 380]]
        lm[48], lm[54] = points[61], points[291]
        return pb.ffhq_quad(lm)

    def _inpaint(self, rgb, mask):
        import numpy as np

        torch = self.torch
        x = torch.from_numpy(np.asarray(rgb, dtype=np.float32) / 255).permute(2, 0, 1)[None].cuda()
        m = torch.from_numpy((np.asarray(mask) > 0).astype(np.float32))[None, None].cuda()
        with torch.no_grad():
            y = self.lama(x, m).clamp(0, 1)
        return (y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)

    @staticmethod
    def _own_colour(aligned, gen_hair, orig, orig_hair):
        """The new hair in the user's own hair colour (Lab: colour and brightness of their hair), its
        light and shade kept; nothing when too little of their hair shows."""
        import cv2
        import numpy as np

        if orig_hair.mean() < 0.02 or gen_hair.mean() < 0.01:
            return aligned
        g = cv2.cvtColor(aligned, cv2.COLOR_RGB2LAB).astype(np.float32)
        o = cv2.cvtColor(orig, cv2.COLOR_RGB2LAB).astype(np.float32)
        out = g.copy()
        for c in range(3):
            gm, gs = g[..., c][gen_hair].mean(), g[..., c][gen_hair].std() + 1e-3
            om, os_ = o[..., c][orig_hair].mean(), o[..., c][orig_hair].std() + 1e-3
            out[..., c] = np.where(gen_hair, (g[..., c] - gm) * np.clip(os_ / gs, 0.6, 1.6) + om, g[..., c])
        soft = cv2.GaussianBlur(gen_hair.astype(np.float32), (0, 0), 2)[..., None]
        rec = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)
        return np.clip(rec * soft + aligned.astype(np.float32) * (1 - soft), 0, 255).astype(np.uint8)

    @staticmethod
    def _jpeg(arr) -> bytes:
        from PIL import Image

        img = Image.fromarray(arr)
        if max(img.size) > MAX_SIDE:
            img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=JPEG_QUALITY)
        return buf.getvalue()

    @modal.method()
    def render(self, face_jpeg: bytes, style_ids: list[str], keep_colour: bool = True,
               full_frame: bool = False) -> dict:
        """As HairFast's render: {"ok", "original", "previews": {id: jpeg}, "failed", "kept", "seconds"}.
        Stable-Hair draws the style on a 512 px face square; only its hair is laid onto the user's own
        photo (paste_back.compose), in the user's own hair colour when `keep_colour`."""
        import cv2
        import numpy as np
        from PIL import Image
        from ref_encoder.adapter import set_scale

        t0 = time.time()
        pb = self.pb
        photo = np.asarray(Image.open(io.BytesIO(face_jpeg)).convert("RGB"))
        pts = self._points(photo)
        if pts is None:
            return {"ok": False, "error_code": "NO_FACE", "message": "No face found."}
        quad = self._quad(pb, pts)
        n = 1024
        aligned_orig = cv2.warpAffine(photo, pb.aligned_to_photo(quad, n), (n, n),
                                      flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)
        orig_labels = self._labels(aligned_orig)
        photo_labels = self._labels(photo, pts)
        try:
            plate = pb.rebuild(photo, pb.old_hair(photo_labels), inpaint=self._inpaint if self.lama is not None else None)
        except Exception as exc:  # noqa: BLE001
            print(f"rebuild failed ({type(exc).__name__}): Telea in compose")
            plate = None
        small = Image.fromarray(aligned_orig).resize((SIZE, SIZE), Image.LANCZOS)
        bald = self.remove_hair(prompt="", negative_prompt="", num_inference_steps=30, guidance_scale=1.5,
                                width=SIZE, height=SIZE, image=small, controlnet_conditioning_scale=0.9,
                                generator=None).images[0]
        previews, failed = {}, {}
        box = (0, 0, photo.shape[1], photo.shape[0]) if full_frame else pb.head_box(quad, (photo.shape[1], photo.shape[0]))
        for sid in style_ids:
            ref = Path(HAIR_REFS) / f"{sid}.png"
            if not ref.exists():
                failed[sid] = "reference not prepared"
                continue
            try:
                reference = np.array(Image.open(ref).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS))
                set_scale(self.pipeline.unet, 1.0)
                g = self.torch.Generator(device="cuda").manual_seed(42)
                sample = self.pipeline("", negative_prompt="", num_inference_steps=30, guidance_scale=1.5,
                                       width=SIZE, height=SIZE, controlnet_condition=np.array(bald),
                                       controlnet_conditioning_scale=1.0, generator=g,
                                       reference_encoder=self.hair_encoder, ref_image=reference).samples
                out = (np.clip(np.asarray(sample).reshape(SIZE, SIZE, 3), 0, 1) * 255).round().astype(np.uint8)
                aligned = np.asarray(Image.fromarray(out).resize((n, n), Image.LANCZOS))
                gen_labels = self._labels(aligned)
                if keep_colour:
                    aligned = self._own_colour(aligned, gen_labels == pb.HAIR, aligned_orig,
                                               orig_labels == pb.HAIR)
                pasted = pb.compose(photo, aligned, quad, gen_labels, orig_labels == pb.HAIR, photo_labels,
                                    plate=plate, original_aligned=aligned_orig, orig_labels=orig_labels)
                x0, y0, x1, y1 = box
                previews[sid] = self._jpeg(pasted[y0:y1, x0:x1])
            except Exception as exc:  # noqa: BLE001 — one bad style must not lose the others
                failed[sid] = f"{type(exc).__name__}: {exc}"[:200]
        x0, y0, x1, y1 = box
        return {"ok": bool(previews), "original": self._jpeg(photo[y0:y1, x0:x1]), "previews": previews,
                "failed": failed, "kept": True, "seconds": round(time.time() - t0, 1),
                **({} if previews else {"error_code": "GPU_ERROR", "message": "No preview could be made."})}

    @modal.method()
    def transfer(self, face_jpeg: bytes, style_ids: list[str], seed: int = 42, steps: int = 30) -> dict:
        """{"bald": jpeg, "results": {id: jpeg}} on the 512 x 512 face crop it was given."""
        import numpy as np
        from PIL import Image
        from ref_encoder.adapter import set_scale

        t0 = time.time()
        face = Image.open(io.BytesIO(face_jpeg)).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
        bald = self.remove_hair(prompt="", negative_prompt="", num_inference_steps=30, guidance_scale=1.5,
                                width=SIZE, height=SIZE, image=face, controlnet_conditioning_scale=0.9,
                                generator=None).images[0]
        out = {}
        for sid in style_ids:
            ref = Path(HAIR_REFS) / f"{sid}.png"
            if not ref.exists():
                continue
            reference = np.array(Image.open(ref).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS))
            set_scale(self.pipeline.unet, 1.0)
            g = self.torch.Generator(device="cuda").manual_seed(seed)
            sample = self.pipeline("", negative_prompt="", num_inference_steps=steps, guidance_scale=1.5,
                                   width=SIZE, height=SIZE, controlnet_condition=np.array(bald),
                                   controlnet_conditioning_scale=1.0, generator=g,
                                   reference_encoder=self.hair_encoder, ref_image=reference).samples
            arr = (np.clip(np.asarray(sample).reshape(SIZE, SIZE, 3), 0, 1) * 255).round().astype("uint8")
            buf = io.BytesIO()
            Image.fromarray(arr).save(buf, "JPEG", quality=95)
            out[sid] = buf.getvalue()
        b = io.BytesIO()
        bald.save(b, "JPEG", quality=95)
        return {"bald": b.getvalue(), "results": out, "seconds": round(time.time() - t0, 1)}


@app.local_entrypoint()
def show_probe(out: str = "stablehair_probe.json") -> None:
    import json

    Path(out).write_text(json.dumps(probe.remote(), indent=1), encoding="utf-8")
    print(f"wrote {out}")


@app.local_entrypoint()
def smoke(face: str, style: str = "", out: str = "stablehair_smoke") -> None:
    """The app's own call (render) on a photo, like the HairFast app's smoke."""
    res = StableHair().render.remote(Path(face).read_bytes(), [s for s in style.split(",") if s])
    print({k: v for k, v in res.items() if k not in ("original", "previews")})
    Path(out).mkdir(parents=True, exist_ok=True)
    if res.get("original"):
        (Path(out) / "original.jpg").write_bytes(res["original"])
    for sid, jpeg in (res.get("previews") or {}).items():
        (Path(out) / f"{sid}.jpg").write_bytes(jpeg)


@app.local_entrypoint()
def compare(face: str, style: str, out: str = "stablehair_out") -> None:
    res = StableHair().transfer.remote(Path(face).read_bytes(), [s for s in style.split(",") if s])
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "bald.jpg").write_bytes(res["bald"])
    for sid, jpeg in res["results"].items():
        (Path(out) / f"{sid}.jpg").write_bytes(jpeg)
    print({"styles": list(res["results"]), "seconds": res["seconds"]})
