"""SmartFit virtual try-on on a Modal GPU (SFR-026; spec §8, §23.8, §23.20).

The only diffusion model in the system (spec §0 principle 2). It runs
IDM-VTON + our DressCode LoRA adapter ("dresscode-v1") on one 24 GB GPU and
turns a user photo + a product photo into a 2D try-on image. Each view of the
app's 360° turntable is one call.

Runs on Modal only (needs `pip install modal` and `modal token new` on the
machine that deploys it). Nothing here is imported by the CPU services.

One-time setup, from the repository root:

    modal run backend/services/tryon/modal_app.py::download_weights   # ~22 GB into a Modal Volume (once)
    modal volume put smartfit-tryon-weights \\
        backend/data/lora-dresscode-results/lora_dresscode/adapter /lora/dresscode-v1
    modal deploy backend/services/tryon/modal_app.py

Smoke test with any full-body photo + garment photo:

    modal run backend/services/tryon/modal_app.py::smoke --person me.jpg --garment tee.jpg

Inputs per call (prepared by services/tryon/main.py): person and garment as
768x1024 JPEG bytes. Steps, as IDM-VTON's own demo (gradio_demo/app.py at
the pinned commit): human parsing + OpenPose -> garment mask
(utils_mask.get_mask_location), DensePose -> pose image, then the try-on
pipeline (30 steps, guidance 2.0, fixed seed). Licence: IDM-VTON and its
preprocessing weights are CC BY-NC-SA 4.0 / academic — fine for this FYP, not
for commercial use.
"""

from __future__ import annotations

import hashlib
import io
import os
import time
from contextlib import nullcontext
from pathlib import Path

import modal

# A change can be tried on the GPU without touching the live app (25 Nov 2026):
#   modal deploy --name smartfit-tryon-test services/tryon/modal_app.py   (then tryon_eval.py --app ...)
APP_NAME = "smartfit-tryon"
IDM_REPO = "https://github.com/yisol/IDM-VTON.git"
IDM_COMMIT = "0d5f3ec2d737487a9bb24e4100936ad254780383"  # same code as the baseline and LoRA training
HF_REPO = "yisol/IDM-VTON"
HF_REVISION = "585a32e74aee241cbc0d0cc3ab21392ca58c916a"  # pinned weights (checked 13 Nov 2026)

WEIGHTS = "/weights"  # Modal Volume
IDM_DIR = f"{WEIGHTS}/idm"  # diffusers folders + preprocessing checkpoints
LORA_DIR = f"{WEIGHTS}/lora/dresscode-v1"
LORA_SHA256 = "c383b0a9728c0c363a35a51b112e9036309eb7671d73ef6a843c069008ca544a"  # spec §23.20

# Read when deploying (on the deploying machine), not inside the container.
GPU = os.environ.get("SMARTFIT_TRYON_GPU", "A10G")  # 24 GB; IDM-VTON peaks ~19 GB (spec §23.8)
MAX_CONTAINERS = int(os.environ.get("SMARTFIT_TRYON_MAX_CONTAINERS", "2"))

HF_PATTERNS = [
    "model_index.json", "scheduler/*", "unet/*", "unet_encoder/*", "vae/*", "text_encoder/*", "text_encoder_2/*",
    "tokenizer/*", "tokenizer_2/*", "image_encoder/*", "densepose/*", "humanparsing/*", "openpose/*",
]

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("torch==2.5.1", "torchvision==0.20.1", index_url="https://download.pytorch.org/whl/cu121")
    .pip_install(
        # the LoRA training/evaluation pins (lora/requirements-lora.txt) ...
        "diffusers==0.25.0", "transformers==4.36.2", "accelerate==0.25.0", "huggingface_hub==0.25.2",
        "safetensors==0.4.5", "peft==0.10.0", "numpy==1.26.4", "pillow==10.4.0", "einops==0.7.0", "tqdm==4.66.5",
        # ... plus what IDM-VTON's preprocessing needs (its environment.yaml; detectron2 is vendored in the repo)
        # onnxruntime-gpu (22 Nov 2026, was onnxruntime): the same package with the CUDA provider too, for
        # the person cut-out; IDM-VTON's parsing still asks for the CPU provider, so it is unchanged
        "opencv-python-headless==4.10.0.84", "onnxruntime-gpu==1.19.2", "scipy==1.11.4", "scikit-image==0.24.0",
        "fvcore==0.1.5.post20221221", "iopath==0.1.9", "omegaconf==2.3.0", "cloudpickle==3.0.0",
        "pycocotools==2.0.8", "av==12.3.0", "matplotlib==3.8.4", "termcolor==2.4.0", "tabulate==0.9.0", "yacs==0.1.8",
        # Real-ESRGAN loader for the garment upscale (21 Nov 2026); MIT, pure torch
        "spandrel==0.4.0",
    )
    .run_commands(f"git clone {IDM_REPO} /opt/idm && git -C /opt/idm checkout {IDM_COMMIT}")
    .env({"HF_HOME": f"{WEIGHTS}/hf_home", "PYTHONUNBUFFERED": "1",
          # less fragmentation when PyTorch and onnxruntime share the GPU (PyTorch's own advice on an OOM)
          "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
          # onnxruntime's CUDA provider finds cuDNN 9 / cuBLAS 12 where torch's wheels installed them
          "LD_LIBRARY_PATH": ":".join(f"/usr/local/lib/python3.11/site-packages/nvidia/{p}/lib" for p in (
              "cudnn", "cublas", "cufft", "curand", "cuda_runtime", "cuda_nvrtc", "cusparse", "cusolver", "nvjitlink"))})
    .add_local_file(Path(__file__).parent / "lora" / "idm.py", "/opt/smartfit/idm.py")
    .add_local_file(Path(__file__).parent / "hair_keep.py", "/opt/smartfit/hair_keep.py")
    .add_local_file(Path(__file__).parent / "top_mask.py", "/opt/smartfit/top_mask.py")
    .add_local_file(Path(__file__).parent / "person_keep.py", "/opt/smartfit/person_keep.py")
    .add_local_file(Path(__file__).parent / "garment_prep.py", "/opt/smartfit/garment_prep.py")
)

# What the model must never invent on the user's own skin, added to IDM-VTON's negative prompt
# when serving (evaluation keeps the original): 20 Nov 2026, once the old long sleeves were
# repainted (top_mask.py), a forearm it had to paint came out with a tattoo sleeve and a watch.
SERVE_NEGATIVE_EXTRA = "tattoo, tattoos, body art, wristwatch, watch, bracelet"

volume = modal.Volume.from_name("smartfit-tryon-weights", create_if_missing=True)

# Real-ESRGAN x2 (xinntao, BSD-3-Clause): sharpens the generated garment 2x before it is laid
# into the user's full-resolution photo (person_keep.compose). 21 Nov 2026, the user's choice
# "zoom + upscaler" over a second diffusion pass.
UPSCALER_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.1/RealESRGAN_x2plus.pth"
UPSCALER = f"{WEIGHTS}/upscale/RealESRGAN_x2plus.pth"
UPSCALER_SHA256 = "49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb"  # checked 21 Nov 2026 (download_upscaler)

# LaMa (big-lama, Suvorov et al. 2022, Apache-2.0): rebuilds the background where the old clothes
# were and the new garment isn't (person_keep.clean_plate). 22 Nov 2026: Telea only smeared the
# surrounding colours inwards (grey bands by the shoulders, a flat beige halo round the trousers).
# The published big-lama.pt (MD5 e3aa4aaa15225a33ec84f9f4bc47e500, the value IOPaint/lama-cleaner
# checks) converted once on a PC to a weights-only safetensors file and put in the Volume:
#   modal volume put smartfit-tryon-weights backend/data/lama/big-lama.safetensors /lama/big-lama.safetensors
LAMA = f"{WEIGHTS}/lama/big-lama.safetensors"
LAMA_SHA256 = "326ae1889b92d07c8819c35eaf561f8b290d057536eeb12524b72997f31005ec"
PLATE_SIDE = 1280  # the rebuild runs on a crop around the person at up to this many pixels
LOW_RES_PERSON_PX = 700  # a person shorter than this in the photo gets a "low resolution" note
DETAIL_PASS = True  # the close-up second pass on a full outfit's top

# BiRefNet-lite (Zheng et al. 2024, MIT; the ONNX export rembg publishes, MD5
# 4fab47adc4ff364be1713e97b7e66334 as rembg checks it): cuts the person out of each generated pass,
# so the garment's own edge decides where the model's picture shows (person_keep.blend_alpha).
# 22 Nov 2026: the parsing counted the model's grey 'shadow' beside shoulders and sleeves as garment.
#   modal volume put smartfit-tryon-weights backend/data/matting/birefnet-lite.onnx /matting/birefnet-lite.onnx
MATTE = f"{WEIGHTS}/matting/birefnet-lite.onnx"
MATTE_SHA256 = "5600024376f572a557870a5eb0afb1e5961636bef4e1e22132025467d0f03333"
app = modal.App(APP_NAME, image=image)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ── one-time weight download ─────────────────────────────────────────────────


@app.function(volumes={WEIGHTS: volume}, timeout=4 * 3600, cpu=4, memory=32768)
def download_weights() -> dict:
    """Pinned IDM-VTON weights into the Volume. The try-on UNet is published
    only as a pickle .bin: it is read once with torch.load(weights_only=True)
    (tensor data only), saved as fp16 safetensors and the .bin deleted — the
    same conversion as the LoRA training (lora/idm.py, spec §23.8)."""
    import torch
    from huggingface_hub import snapshot_download
    from safetensors.torch import save_file

    root = Path(IDM_DIR)
    unet_st = root / "unet" / "diffusion_pytorch_model.safetensors"
    patterns = HF_PATTERNS if not unet_st.exists() else [p for p in HF_PATTERNS if p != "unet/*"] + ["unet/config.json"]
    snapshot_download(HF_REPO, revision=HF_REVISION, local_dir=str(root), allow_patterns=patterns)
    pickle_path = root / "unet" / "diffusion_pytorch_model.bin"
    if not unet_st.exists():
        print("Converting the try-on UNet to fp16 safetensors (weights_only load)...")
        try:
            state = torch.load(pickle_path, map_location="cpu", weights_only=True, mmap=True)
        except RuntimeError:
            state = torch.load(pickle_path, map_location="cpu", weights_only=True)
        half = {k: v.to(torch.float16).contiguous() for k, v in state.items()}
        del state
        partial = unet_st.with_suffix(".part")
        save_file(half, str(partial))
        partial.rename(unet_st)
    if pickle_path.exists():
        pickle_path.unlink()
    volume.commit()
    files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and "/.cache" not in str(p))
    lora = Path(LORA_DIR) / "adapter_model.safetensors"
    result = {"files": len(files), "lora_uploaded": lora.exists()}
    print(result)
    return result


@app.function(volumes={WEIGHTS: volume}, timeout=1800, cpu=2)
def download_upscaler() -> dict:
    """The Real-ESRGAN x2 weights into the Volume (once); returns their SHA-256 to pin."""
    import urllib.request

    target = Path(UPSCALER)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        partial = target.with_suffix(".part")
        urllib.request.urlretrieve(UPSCALER_URL, partial)
        partial.rename(target)
        volume.commit()
    result = {"bytes": target.stat().st_size, "sha256": _sha256(target)}
    print(result)
    return result


# ── the try-on model ─────────────────────────────────────────────────────────


class NoPerson(Exception):
    pass


@app.cls(gpu=GPU, volumes={WEIGHTS: volume}, timeout=600, scaledown_window=120, max_containers=MAX_CONTAINERS)
class TryOn:
    @modal.enter()
    def load(self) -> None:
        import sys

        import torch

        started = time.time()
        self.cover_legs, self.notes, self.bottom = False, [], None
        self.fixes_off: tuple[str, ...] = ()  # person_keep.FIXES switched off for this call (A/B tests)
        self.debug: dict = {}  # pictures a test run saves (generate resets it per call)
        os.environ["HF_HUB_OFFLINE"] = "1"  # everything comes from the Volume
        # Every torch.load (OpenPose's .pth) reads tensors only, never code.
        os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
        sys.path[:0] = ["/opt/idm", "/opt/idm/gradio_demo", "/opt/smartfit"]
        self._link_preprocess_weights()

        import idm  # backend/services/tryon/lora/idm.py, shipped with the image
        from diffusers import AutoencoderKL, DDPMScheduler
        from src.unet_hacked_garmnet import UNet2DConditionModel as GarmentUNet
        from src.unet_hacked_tryon import UNet2DConditionModel as TryonUNet
        from transformers import (
            AutoTokenizer,
            CLIPTextModel,
            CLIPTextModelWithProjection,
            CLIPVisionModelWithProjection,
        )

        fp16 = torch.float16
        d = IDM_DIR
        c = idm.Components(
            unet=TryonUNet.from_pretrained(f"{d}/unet", torch_dtype=fp16),
            unet_encoder=GarmentUNet.from_pretrained(f"{d}/unet_encoder", torch_dtype=fp16),
            vae=AutoencoderKL.from_pretrained(f"{d}/vae", torch_dtype=fp16),
            text_encoder=CLIPTextModel.from_pretrained(f"{d}/text_encoder", torch_dtype=fp16),
            text_encoder_2=CLIPTextModelWithProjection.from_pretrained(f"{d}/text_encoder_2", torch_dtype=fp16),
            tokenizer=AutoTokenizer.from_pretrained(f"{d}/tokenizer", use_fast=False),
            tokenizer_2=AutoTokenizer.from_pretrained(f"{d}/tokenizer_2", use_fast=False),
            image_encoder=CLIPVisionModelWithProjection.from_pretrained(f"{d}/image_encoder", torch_dtype=fp16),
            scheduler=DDPMScheduler.from_pretrained(f"{d}/scheduler"),
        )
        for m in (c.unet, c.unet_encoder, c.vae, c.text_encoder, c.text_encoder_2, c.image_encoder):
            m.requires_grad_(False)
            m.eval()

        # DressCode LoRA (spec §23.20): applied in place; switched off per call
        # with disable_adapter() for categories that don't use it.
        self.lora = None
        adapter = Path(LORA_DIR) / "adapter_model.safetensors"
        if adapter.exists():
            if _sha256(adapter) != LORA_SHA256:
                raise RuntimeError("LoRA adapter checksum mismatch: re-upload dresscode-v1")
            from peft import PeftModel

            self.lora = PeftModel.from_pretrained(c.unet, LORA_DIR)
            self.lora.eval()
            unet = self.lora.get_base_model()
        else:
            print("LoRA adapter not found in the Volume: running the base model only.")
            unet = c.unet
        self.pipe = idm.build_pipeline(c, d, unet)
        self.idm = idm
        import hair_keep  # backend/services/tryon/hair_keep.py, shipped with the image
        import top_mask  # backend/services/tryon/top_mask.py, shipped with the image

        self.hair_keep = hair_keep
        self.top_mask = top_mask
        import garment_prep  # backend/services/tryon/garment_prep.py
        import person_keep  # backend/services/tryon/person_keep.py

        self.person_keep = person_keep
        self.garment_prep = garment_prep
        self.upscaler = None
        if Path(UPSCALER).exists() and (not UPSCALER_SHA256 or _sha256(Path(UPSCALER)) == UPSCALER_SHA256):
            from spandrel import ModelLoader

            # read as tensors only (the container forbids code in weight files), then handed over
            state = torch.load(UPSCALER, map_location="cpu", weights_only=True)
            state = state.get("params_ema") or state.get("params") or state
            self.upscaler = ModelLoader().load_from_state_dict(state).cuda().eval()
        else:
            print("Upscaler weights missing or changed: garments are resized without it.")
        self.lama = None
        if Path(LAMA).exists() and _sha256(Path(LAMA)) == LAMA_SHA256:
            from safetensors.torch import load_file
            from spandrel import ModelLoader

            self.lama = ModelLoader().load_from_state_dict(load_file(LAMA)).model.cuda().eval()
        else:
            print("LaMa weights missing or changed: the background is rebuilt with Telea.")
        self.matte = self.matte_cpu = None
        if Path(MATTE).exists() and _sha256(Path(MATTE)) == MATTE_SHA256:
            import onnxruntime as ort

            # IDM-VTON needs nearly all the GPU while it draws: onnxruntime takes only what each run
            # asks for and gives it back after the run (22 Nov 2026: its pool kept ~5 GB and the
            # second pass ran out of memory)
            cuda = ("CUDAExecutionProvider", {"arena_extend_strategy": "kSameAsRequested",
                                              "cudnn_conv_algo_search": "HEURISTIC", "cudnn_conv_use_max_workspace": "0"})
            self.matte = ort.InferenceSession(MATTE, providers=[cuda, "CPUExecutionProvider"])
            self.matte_run = ort.RunOptions()
            self.matte_run.add_run_config_entry("memory.enable_memory_arena_shrinkage", "gpu:0")
            print(f"Person cut-out on {self.matte.get_providers()[0]}")
        else:
            print("Cut-out weights missing or changed: the parsing decides where the garment shows.")

        # Preprocessing for arbitrary user photos, as gradio_demo/app.py.
        import apply_net
        from detectron2.data.detection_utils import _apply_exif_orientation, convert_PIL_to_numpy
        from detectron2.engine.defaults import DefaultPredictor
        from preprocess.humanparsing.run_parsing import Parsing
        from preprocess.openpose.run_openpose import OpenPose
        from utils_mask import get_mask_location

        self.parsing = Parsing(0)
        self.openpose = OpenPose(0)
        self.openpose.preprocessor.body_estimation.model.to("cuda:0")
        args = apply_net.create_argument_parser().parse_args((
            "show", "/opt/idm/configs/densepose_rcnn_R_50_FPN_s1x.yaml", f"{d}/densepose/model_final_162be9.pkl",
            "dp_segm", "-v", "--opts", "MODEL.DEVICE", "cuda",
        ))
        cfg = apply_net.ShowAction.setup_config(args.cfg, args.model, args, [])
        self.dp_predictor = DefaultPredictor(cfg)  # built once, not per photo
        self.dp_context = apply_net.ShowAction.create_context(args, cfg)
        self.dp_show = apply_net.ShowAction
        self.to_bgr = lambda img: convert_PIL_to_numpy(_apply_exif_orientation(img), format="BGR")
        self.get_mask_location = get_mask_location
        torch.backends.cudnn.benchmark = True
        print(f"TryOn ready in {time.time() - started:.0f} s (LoRA: {'on' if self.lora else 'off'})")

    @staticmethod
    def _link_preprocess_weights() -> None:
        """The repo's ckpt/ files are placeholders; point them at the Volume."""
        for rel in ("humanparsing/parsing_atr.onnx", "humanparsing/parsing_lip.onnx",
                    "openpose/ckpts/body_pose_model.pth", "densepose/model_final_162be9.pkl"):
            target = Path(IDM_DIR) / rel
            link = Path("/opt/idm/ckpt") / rel
            if not target.exists():
                raise RuntimeError(f"missing {target}: run download_weights first")
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(target)

    def _masks(self, person, category: str):
        import numpy as np
        import torch
        from PIL import Image

        small = person.resize((384, 512))
        parse, _ = self.parsing(small)
        seen = small  # what OpenPose and DensePose look at
        if self.person_keep.fix_on("main_person_only", self.fixes_off):
            # 1 Dec 2026, w07: OpenPose picked a man standing behind the user, so the pose, the mask and
            # the drawing followed him. Others in the photo are blurred away for the pose models and
            # their parsed clothes dropped from the mask; the model still gets the real photo.
            mine = self.person_keep.main_person(np.array(parse))
            if mine is not None and self.person_keep.others_in_photo(np.array(parse), mine):
                seen = self.person_keep.isolate(small, mine)
                parse = Image.fromarray(np.where(mine, np.array(parse), 0).astype(np.uint8))
                self.debug["isolated"] = seen
        try:
            keypoints = self.openpose(seen)
        except (IndexError, AssertionError, ValueError) as exc:  # no body found
            raise NoPerson from exc
        pts = np.array(keypoints["pose_keypoints_2d"]).reshape(-1, 2)
        if category != "lower_body" and (not pts[2].any() or not pts[5].any()):  # both shoulders needed
            raise NoPerson
        # the old top showing between long hair is not hair (person_keep.hair_spill, 23 Nov 2026)
        parse = Image.fromarray(self.person_keep.hair_spill(np.array(parse), small).astype(np.uint8))
        model_type = "hd" if category == "upper_body" else "dc"  # VITON-HD vs DressCode arm width
        mask, _ = self.get_mask_location(model_type, category, parse, keypoints)
        mask = self.hair_keep.mask_without_hair(mask, parse)  # long hair is never repainted
        if category == "upper_body":  # a sleeve over the trousers, parsed as trousers, is repainted too
            mask = self.top_mask.cover_old_sleeves(mask, parse, small)
        img_bgr = self.to_bgr(seen)
        with torch.no_grad():
            instances = self.dp_predictor(img_bgr)["instances"]
        if len(instances) == 0:
            raise NoPerson
        self.last_hands, self.last_body = self._dp_parts(instances, (512, 384))
        vis = self.dp_show.execute_on_outputs(self.dp_context, {"image": img_bgr}, instances)
        pose = Image.fromarray(vis[:, :, ::-1]).resize((768, 1024))
        self.last_keypoints = pts  # (18, 2) in the 384x512 analysis frame
        if category == "dresses" and self.cover_legs:
            # an outfit with trousers: the legs may be painted too, bare or not (person_keep.leg_area)
            m = np.array(mask.convert("L")) > 127
            legs = self.person_keep.leg_area(np.array(parse), pts, self.bottom)
            if legs.shape != m.shape:
                legs = np.array(Image.fromarray(legs.astype(np.uint8) * 255).resize(m.shape[::-1])) > 127
            mask = Image.fromarray(((m | legs) * 255).astype(np.uint8))
        return mask.resize((768, 1024)), pose, parse

    @staticmethod
    def _dp_parts(instances, shape):
        """DensePose's two hand surfaces (chart parts 3 and 4) and its whole body surface (every
        part: the body under loose clothes, roughly) of the most certain person, at `shape` (the
        384x512 analysis frame). (None, None) when it can't be read."""
        import numpy as np

        try:
            from densepose.vis.extractor import DensePoseResultExtractor

            results, boxes = DensePoseResultExtractor()(instances)
            scores = instances.scores.cpu().numpy() if instances.has("scores") else np.ones(len(results))
            i = int(np.argmax(scores))
            lab = results[i].labels.cpu().numpy()
            x0, y0 = max(0, int(boxes[i][0])), max(0, int(boxes[i][1]))
            h, w = min(lab.shape[0], shape[0] - y0), min(lab.shape[1], shape[1] - x0)
            hands, body = np.zeros(shape, dtype=bool), np.zeros(shape, dtype=bool)
            if h > 0 and w > 0:
                hands[y0:y0 + h, x0:x0 + w] = np.isin(lab[:h, :w], (3, 4))
                body[y0:y0 + h, x0:x0 + w] = lab[:h, :w] > 0
            return hands, (body if body.any() else None)
        except Exception as exc:  # noqa: BLE001 — the keypoint hands still apply
            print(f"densepose parts skipped: {type(exc).__name__}: {exc}")
            return None, None

    def _upscale(self, img):
        """2x Real-ESRGAN (falls back to a plain resize)."""
        import numpy as np
        import torch
        from PIL import Image

        if self.upscaler is None:
            return img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
        x = torch.from_numpy(np.asarray(img.convert("RGB"), dtype=np.float32) / 255).permute(2, 0, 1)[None].cuda()
        with torch.no_grad():
            y = self.upscaler(x).clamp(0, 1)
        sharp = Image.fromarray((y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8))
        # mostly Real-ESRGAN, a little plain resize, a light sharpen (person_keep.finish_upscale)
        soft = img.resize(sharp.size, Image.LANCZOS)
        return self.person_keep.finish_upscale(soft, sharp)

    def _inpaint(self, rgb, mask):
        """LaMa on the GPU: RGB uint8 + mask (nonzero = rebuild) at the same size, multiples of 8."""
        import numpy as np
        import torch

        if self.lama is None:
            return self.person_keep.telea(rgb, mask)
        x = torch.from_numpy(np.asarray(rgb, dtype=np.float32) / 255).permute(2, 0, 1)[None].cuda()
        m = torch.from_numpy((np.asarray(mask) > 0).astype(np.float32))[None, None].cuda()
        with torch.no_grad():
            y = self.lama(x, m).clamp(0, 1)
        out = (y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)
        del x, m, y
        torch.cuda.empty_cache()  # IDM-VTON needs the room next
        return out

    def _matte(self, img):
        """The person cut out of a generated picture (0..1, 1024x1024), or None."""
        import torch

        if self.matte is None:
            return None
        pk = self.person_keep
        feed = {self.matte.get_inputs()[0].name: pk.matte_input(img)}
        torch.cuda.empty_cache()  # what PyTorch holds but doesn't use goes back first
        try:
            out = pk.matte_output(self.matte.run(None, feed, self.matte_run)[0])
            print(f"cut-out done; GPU free {torch.cuda.mem_get_info()[0] / 2**30:.1f} GiB")
            return out
        except Exception as exc:  # noqa: BLE001 — on the CPU instead (slower), then the parsing decides
            print(f"cut-out on the GPU failed ({type(exc).__name__}): trying the CPU")
        try:
            if self.matte_cpu is None:
                import onnxruntime as ort

                self.matte_cpu = ort.InferenceSession(MATTE, providers=["CPUExecutionProvider"])
            return pk.matte_output(self.matte_cpu.run(None, feed)[0])
        except Exception as exc:  # noqa: BLE001
            print(f"cut-out skipped: {type(exc).__name__}: {exc}")
            return None

    def _parse(self, img):
        import numpy as np

        parse, _ = self.parsing(img.resize((384, 512)))
        return np.array(parse)

    def _garment_input(self, garment_raw, category: str, caption: str):
        """The product photo as IDM-VTON should see it: cut out of a model photo (garment_prep),
        and the caption with a contrast collar named. Never fails: falls back to the photo.
        Also the top alone (trousers left out), for the detail pass of a suit (None: no cut)."""
        try:
            parse = self._parse(garment_raw)
            self.debug["gparse"] = parse
            matte = self._matte(garment_raw)  # the model in the photo, without plants, props or room
            fill = self._inpaint if self.lama is not None else None  # LaMa rebuilds fabric under hands and hair
            cut = self.garment_prep.extract(garment_raw, parse, category, matte=matte, inpaint=fill)
            top = (self.garment_prep.extract(garment_raw, parse, "upper_body", matte=matte, inpaint=fill)
                   if category == "dresses" else None)
            caption = self.garment_prep.with_collar(caption, self.garment_prep.collar_colour(garment_raw, parse, category))
            return (cut or garment_raw), caption, cut is not None, top
        except Exception as exc:  # noqa: BLE001
            print(f"garment prep skipped: {type(exc).__name__}: {exc}")
            return garment_raw, caption, False, None

    def _layer(self, canvas, plate, box_px, work, work_mask, work_pose, work_parse, pts, garment, category: str,
               caption: str, long_sleeve: bool, use_lora: bool, seed: int, steps: int, fixed=None,
               hands=None, body=None):
        """One IDM-VTON pass on `work` (the 768x1024 view of `canvas` inside box_px; None = all of it),
        laid into `canvas` at its full resolution. Only the new garment comes from the model: the face,
        beard, hair, glasses, hands, body width and background stay as they are in `canvas`, and where
        the old clothes were and the new garment isn't, the clean `plate` (the background without the
        person) shows (person_keep.py). `fixed` (384x512 in the window): more that must not change;
        `hands`: DensePose's hands in the window. Returns (picture, gen_parse, out, keep, alpha, base);
        picture is None when the keeping failed (then `out` is the plain generated window)."""
        import numpy as np
        from PIL import Image

        pk = self.person_keep
        kp = np.asarray(pts, dtype=float) if pts is not None else None
        orig_parse = np.array(work_parse)
        keep = pk.keep_mask(orig_parse, kp, hands, off=self.fixes_off)
        if hands is not None:
            self.debug.setdefault("hands", hands.astype(np.uint8) * 18)
        if fixed is not None:
            keep = keep | fixed
        try:  # the mask covers all the old clothes (and the forearms for a long sleeve), never the head or hands
            small_mask = np.asarray(work_mask.convert("L").resize((384, 512))) > 127
            down_to = pk.knee_row(kp, orig_parse.shape) if pk.long_top(caption, category) else None
            grown = pk.paint_mask(small_mask, orig_parse, category, keep, long_sleeve, down_to)
            if pk.fix_on("main_person_only", self.fixes_off):  # never another person in the photo (w07)
                mine = pk.main_person(orig_parse)
                if mine is not None:
                    grown &= mine
            work_mask = Image.fromarray((pk.model_mask(grown, keep) * 255).astype(np.uint8))  # smooth outline
        except Exception as exc:  # noqa: BLE001
            print(f"mask growth skipped: {type(exc).__name__}: {exc}")
        ctx = self.lora.disable_adapter() if (self.lora and not use_lora) else nullcontext()
        with ctx:
            out = self.idm.generate(self.pipe, work, garment, work_mask, work_pose, caption, seed, steps,
                                    negative=f"{self.idm.NEGATIVE}, {SERVE_NEGATIVE_EXTRA}")
        out = self.hair_keep.paste_hair_back(work, out, work_parse)  # the user's own hair, pixel for pixel
        try:
            gen_parse = self._parse(out)
            # the body as wide as the person's own (never narrower), from the shoulders to the hips
            rows = None
            if kp is not None and kp[2].any() and kp[5].any():
                top = int(max(kp[2][1], kp[5][1]) + 512 * 0.04)
                hips = [kp[i][1] for i in (8, 11) if kp[i].any()]
                rows = (top, int(max(hips)) if hips else 512)
            scale = pk.body_scale(orig_parse, gen_parse, rows, body=body)
            if scale.max() > 1.001:  # only then is the picture changed and worth parsing again
                out = pk.widen_to_body(out, gen_parse, scale)
                gen_parse = self._parse(out)
            paint = np.asarray(work_mask.convert("L").resize((384, 512))) > 127
            # invented hair, legs drawn over the person's own trousers, wrongly coloured trousers
            report: set[str] = set()
            long_garment = pk.long_top(caption, category)
            out, fixed_px = pk.fix_generated(out, work, gen_parse, orig_parse, paint, category, garment,
                                             report=report, keypoints=kp, long_garment=long_garment,
                                             off=self.fixes_off)
            if fixed_px:
                gen_parse = self._parse(out)
            # arms or legs drawn where the person has none (longer or wider than their own): background
            fake = pk.invented_limbs(gen_parse, orig_parse, paint, body)
            if category == "upper_body" and not long_garment and pk.fix_on("trousers_below_top", self.fixes_off):
                fake = fake | pk.trouser_band(gen_parse, orig_parse, paint, kp)[1]  # beside the trousers: background
            if fake.any():
                report.add("limbs_trimmed")
            if fixed is None:  # the first pass is the one that judges the photo
                self.notes.extend(pk.accuracy_notes(orig_parse, gen_parse, paint, kp, body,
                                                    category, self.cover_legs))
            else:
                report.discard("layered")  # the close-up's "own top" is the first pass's drawing
            self.notes.extend(sorted(report))
            matte = self._matte(out)
            rec = {"canvas": canvas, "box": box_px, "work": work, "out": out, "garment": garment,
                   "gen_parse": gen_parse, "orig_parse": orig_parse, "keep": keep, "paint": paint,
                   "kp": kp, "hands": hands, "fixed": fixed, "body": body, "fake": fake,
                   "matte": None if matte is None else (matte * 255).round().astype(np.uint8)}

            def upscale(img):
                rec["sharp"] = self._upscale(img)
                return rec["sharp"]

            picture, gen_parse, out, alpha, base = pk.lay_layer(canvas, plate, box_px, work, out, garment,
                                                                gen_parse, orig_parse, keep, paint, upscale,
                                                                matte=matte, fake=fake, off=self.fixes_off)
            rec.update(picture=picture, alpha=alpha, base=base)
            self.layers.append(rec)
            return picture, gen_parse, out, keep, alpha, base
        except Exception as exc:  # noqa: BLE001 — the plain generated view is still a valid result
            print(f"person keep skipped: {type(exc).__name__}: {exc}")
            return None, None, out, keep, None, None

    @modal.method()
    def prepare_training(self, result_jpeg: bytes, category: str) -> dict:
        """For the retrain kit (lora/feedback_pack.py, 22 Nov 2026): what IDM-VTON's training needs
        for one try-on a shopper accepted, from the result itself: the garment-area mask (PNG) and the
        DensePose picture (JPEG), both 768x1024, as the training data (data.py) reads them."""
        from PIL import Image

        idm = {"upper": "upper_body", "lower": "lower_body", "dress": "dresses"}.get(category, category)
        person = Image.open(io.BytesIO(result_jpeg)).convert("RGB").resize((768, 1024), Image.LANCZOS)
        self.cover_legs, self.bottom = False, None  # the training masks are IDM-VTON's own
        try:
            mask, pose, _ = self._masks(person, idm)
        except NoPerson:
            return {"ok": False}
        m, p = io.BytesIO(), io.BytesIO()
        mask.convert("L").save(m, "PNG")
        pose.convert("RGB").save(p, "JPEG", quality=95)
        return {"ok": True, "mask_png": m.getvalue(), "densepose_jpeg": p.getvalue()}

    @modal.method()
    def generate(self, person_jpeg: bytes, garment_jpeg: bytes, category: str, caption: str,
                 use_lora: bool = True, seed: int = 42, steps: int = 30, person_full_jpeg: bytes | None = None,
                 save_as: str | None = None, cover_legs: bool = False, fixes_off: list[str] | None = None) -> dict:
        """One view. 21 Nov 2026: only the clothing area changes; the face, beard, hair, glasses,
        expression, hands, pose, body width and background stay the user's own, at the photo's
        full resolution (up to 1536x2048). See person_keep.py. `cover_legs`: the outfit has trousers
        (from its name, services/tryon/main.py); the product photo can say so too. `fixes_off`: names of
        person_keep.FIXES to switch off for this call (A/B tests from tryon_eval.py; the app sends none)."""
        import numpy as np
        from PIL import Image

        if category not in ("upper_body", "lower_body", "dresses"):
            return {"ok": False, "error_code": "BAD_REQUEST", "message": f"unknown category {category!r}"}
        started = time.time()
        full = Image.open(io.BytesIO(person_full_jpeg or person_jpeg)).convert("RGB")
        person = full.resize((768, 1024), Image.LANCZOS)
        garment_raw = Image.open(io.BytesIO(garment_jpeg)).convert("RGB")
        self.debug, self.layers, self.replay, self.notes = {}, [], {}, []
        self.fixes_off = tuple(fixes_off or ())
        garment, caption, cut, top_cut = self._garment_input(garment_raw, category, caption)
        garment = garment.resize((768, 1024), Image.LANCZOS)
        pk = self.person_keep
        self.cover_legs = category == "dresses" and (cover_legs or pk.has_bottom(caption, self.debug.get("gparse")))
        # the lower piece's own cut (gharara, sharara, palazzo ...) shapes the leg area (24 Nov 2026)
        self.bottom = pk.bottom_type(caption) if self.cover_legs else None
        try:
            mask, pose, parse = self._masks(person, category)
        except NoPerson:
            return {"ok": False, "error_code": "NO_PERSON", "message": "No full body found in the photo."}
        pts, hands, body = self.last_keypoints, self.last_hands, self.last_body
        person_rows = np.flatnonzero((np.array(parse) > 0).any(axis=1))
        if len(person_rows) and (person_rows[-1] - person_rows[0] + 1) / 512 * full.height < LOW_RES_PERSON_PX:
            self.notes.append("low_res")  # few pixels of the person to work from
        # the background without the person, rebuilt by LaMa from the true background (person_keep.clean_plate)
        plate = pk.clean_plate(full, pk.plate_person(np.array(parse)), inpaint=self._inpaint, max_side=PLATE_SIDE)
        self.replay.update(full=full, parse_full=np.array(parse), plate=plate, kp_full=pts, hands_full=hands,
                           cover_legs=np.array(self.cover_legs), caption=np.array(caption),
                           fixes_off=np.array(",".join(self.fixes_off)))
        # zoom: the model works on a window around the garment area, at 768x1024
        box_px, work, work_mask, work_pose, work_parse = None, person, mask, pose, parse
        box = pk.zoom_box(np.asarray(mask.convert("L").resize((192, 256))))
        if box is not None:
            box_px = pk.to_pixels(box, full.size)
            crop = full.crop(box_px).resize((768, 1024), Image.LANCZOS)
            try:
                work_mask, work_pose, work_parse = self._masks(crop, category)
                pts, hands, body = self.last_keypoints, self.last_hands, self.last_body
                work = crop
            except NoPerson:  # the window lost the shoulders: work on the whole photo
                box_px = None
        long_sleeve = any(w in caption.lower() for w in ("long sleeve", "full sleeve", "long-sleeve"))
        prep = time.time() - started
        lora_on = bool(self.lora) and use_lora
        final, gen_parse, out, keep1, alpha1, base1 = self._layer(
            full, plate, box_px, work, work_mask, work_pose, work_parse, pts, garment, category, caption,
            long_sleeve, use_lora, seed, steps, hands=hands, body=body)
        kept, detail = final is not None, False
        if not kept:
            final = out
        elif category == "dresses" and DETAIL_PASS:
            # a suit drawn full length: the top again, zoomed, so its collar, buttons and embroidery
            # are drawn at about twice the size (the trousers stay from the first pass). 25 Nov 2026:
            # also when the first pass was zoomed (most full-length photos): its maps are put in the
            # whole picture's frame first (person_keep.to_whole).
            if box_px is not None:
                gen_parse, keep1, alpha1 = pk.to_whole(gen_parse, keep1, alpha1, box_px, final.size)
            dbox = pk.detail_box(gen_parse)
            dpx = pk.to_pixels(dbox, full.size) if dbox is not None else None
            if dpx is not None and pk.detail_gain(box_px, dpx, full.size) < pk.DETAIL_MIN_GAIN:
                print(f"detail pass skipped: the top is already drawn large (gain {pk.detail_gain(box_px, dpx, full.size):.2f})")
                dbox = None
            if dbox is not None:
                self.debug["pass1"], self.debug["parse1"] = final, gen_parse
                crop2 = final.crop(dpx).resize((768, 1024), Image.LANCZOS)
                top_garment = (top_cut or garment).resize((768, 1024), Image.LANCZOS)
                try:
                    m2, pose2, parse2 = self._masks(crop2, "upper_body")
                    # it may only redraw the top, sleeves and collar of the first pass: hands, face, trousers stay
                    fixed = pk.detail_fixed(gen_parse, keep1, dbox)
                    # laid onto the picture with the first pass's top taken back to the clean background
                    kp2, hands2, body2 = self.last_keypoints, self.last_hands, self.last_body
                    keep2 = pk.keep_mask(np.array(parse2), np.asarray(kp2, dtype=float) if kp2 is not None else None,
                                         hands2, off=self.fixes_off) | fixed
                    paint2 = pk.paint_mask(np.asarray(m2.convert("L").resize((384, 512))) > 127, np.array(parse2),
                                           "upper_body", keep2, long_sleeve)
                    # the first top goes back to the background only where the detail pass will paint
                    # (22 Nov 2026: elsewhere, e.g. a wrist next to the kept hand, the bare wall showed)
                    hold2 = 1 - pk.place(paint2, dpx, final.size)
                    takeback = pk.top_alpha(gen_parse, keep1, alpha1, hold2)
                    canvas2 = Image.composite(plate, final, takeback)  # the clean wall, never the old clothes
                    self.replay.update(hold2=hold2, gen_parse1=gen_parse, dpx=np.array(dpx))
                    final2, gen2, _, _, alpha2, _ = self._layer(
                        canvas2, plate, dpx, crop2, m2, pose2, parse2, kp2, top_garment, "upper_body",
                        caption, long_sleeve, use_lora, seed, steps, fixed=fixed, hands=hands2, body=body2)
                    if final2 is not None:
                        # where the close-up draws nothing over the person, the first pass comes back
                        final2 = pk.merge_detail(final, final2, canvas2, alpha2, dpx, self.layers[-1].get("matte"))
                        final, gen_parse, detail = final2, gen2, True
                        self.debug["garment2"] = top_garment
                except NoPerson:
                    print("detail pass skipped: no shoulders in the window")
        self.debug["parse"] = gen_parse
        buf = io.BytesIO()
        # q92 4:2:0 keeps a 1536x2048 result near 1 MB (q93 4:4:4 was ~2.5 MB: too big to come back over
        # a slow connection, 21 Nov 2026); the fabric detail is in the luminance, which is kept in full
        final.convert("RGB").save(buf, "JPEG", quality=92, optimize=True)
        image = buf.getvalue()
        if save_as:  # tests from a PC: the picture waits in the Volume (modal volume get) instead of the reply
            target = Path(WEIGHTS) / "debug" / f"{save_as}.jpg"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(image)
            garment.save(target.with_name(f"{save_as}_garment.jpg"), quality=92)  # what the model was shown
            for key, item in self.debug.items():  # body-part maps: one grey level (x14) per label
                if item is None:
                    continue
                if isinstance(item, np.ndarray):
                    Image.fromarray((item * 14).astype(np.uint8)).save(target.with_name(f"{save_as}_{key}.png"))
                else:
                    item.convert("RGB").save(target.with_name(f"{save_as}_{key}.jpg"), quality=90)
            # every pass's inputs and outputs, so its laying-in can be replayed on a PC (scripts/tryon_replay.py)
            arrays = {}
            for key, val in list(self.replay.items()) + [
                    (f"l{i}_{k}", v) for i, rec in enumerate(self.layers, 1) for k, v in rec.items()]:
                if val is None:
                    continue
                arrays[key] = np.asarray(val) if not isinstance(val, tuple) else np.array(val)
            np.savez_compressed(target.with_name(f"{save_as}_replay.npz"), category=np.array(category), **arrays)
            volume.commit()
            image = b""
        notes = list(dict.fromkeys(self.notes))  # in order, once each
        if not kept:
            notes.append("plain_result")
        return {"ok": True, "image": image, "bytes": len(buf.getvalue()), "lora": lora_on, "kept": kept, "zoom": box_px is not None,
                "notes": notes,
                "detail": detail, "garment_cut": cut, "caption": caption, "size": list(final.size),
                "seconds": {"preprocess": round(prep, 1), "total": round(time.time() - started, 1)}}


@app.local_entrypoint()
def smoke(person: str, garment: str, category: str = "upper_body", caption: str = "t-shirt",
          out: str = "tryon_smoke.jpg", lora: bool = True, cover_legs: bool = False) -> None:
    """Quick check from your PC: one try-on with local image files."""
    from PIL import Image

    def framed(path: str, size=(768, 1024)) -> bytes:
        buf = io.BytesIO()
        img = Image.open(path).convert("RGB")
        w, h = img.size
        if w * 4 > h * 3:  # wider than 3:4: crop the sides, as the service does
            cw = round(h * 3 / 4)
            img = img.crop(((w - cw) // 2, 0, (w - cw) // 2 + cw, h))
        img.resize(size, Image.LANCZOS).save(buf, "JPEG", quality=95)
        return buf.getvalue()

    started = time.time()
    name = Path(out).stem
    res = TryOn().generate.remote(framed(person), framed(garment), category, caption, lora,
                                  person_full_jpeg=framed(person, (1536, 2048)), save_as=name,
                                  cover_legs=cover_legs)
    if not res["ok"]:
        print("FAILED:", res)
        return
    info = {k: res.get(k) for k in ("kept", "zoom", "detail", "garment_cut", "caption", "size", "bytes")}
    print(f"done in {time.time() - started:.0f} s (LoRA {res['lora']}, {res['seconds']}, {info})")
    print(f"fetch it with: modal volume get smartfit-tryon-weights debug/{name}.jpg {out}")
