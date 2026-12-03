"""Hairstyle drawing with Qwen-Image-Edit-2511 on Modal (2 Dec 2026, the user: "the hairstyle image generation
is too bad ... use an open source model ... remove the original hair and place the hairstyle properly on the
head"; chose Qwen-Image-Edit-2511 after the research and a side-by-side test against HairFastGAN, then the
fast mode with one GPU per style).

Qwen-Image-Edit-2511 (Alibaba, 20B, Apache 2.0, huggingface.co/Qwen/Qwen-Image-Edit-2511) gets the user's
photo AND the catalog style's HAIR ALONE on grey (its alpha mask: with the reference person's whole photo it
copied their face, and gave a clean-shaven man a beard), with an instruction: replace the hair completely
with that style in the user's own colour, keep everything else. Fast mode: the Lightning LoRA
(lightx2v/Qwen-Image-Edit-2511-Lightning, Apache 2.0), 8 steps without CFG.

This app only DRAWS. The hairstyle app (modal_app.py, HairFast.render(generated=...)) then lays ONLY the new
hair onto the user's real photo (paste_back.py: own face, beard, clothes and background kept; where the old
hair was, the wall is rebuilt): Qwen redraws the whole picture, and in the test it replaced the background
with the reference's grey.

No free hosted API exists for it (Alibaba removed the image-edit free quota on 29 Oct 2026; Hugging Face's
free GPU time is seconds), so it runs on the project's Modal account.

    modal deploy services/hairstyle/qwen_hair_app.py                         # the app's service
    modal run services/hairstyle/qwen_hair_app.py::setup                     # CPU: weights into the Volume
    modal run services/hairstyle/qwen_hair_app.py::main --pairs person.jpg=style-id,...  [--slow]   # GPU test

Test results: datasets/tryon-test-kit/hair-qwen-2026-12-02/<person>/<style>.jpg
"""


import io
import math
from pathlib import Path

import modal

APP_NAME = "smartfit-qwenhair"
MODEL = "Qwen/Qwen-Image-Edit-2511"
LIGHTNING = "lightx2v/Qwen-Image-Edit-2511-Lightning"
LIGHTNING_FILE = "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors"
VOL = "/vol"
FAST_STEPS, SLOW_STEPS, SLOW_CFG = 8, 40, 4.0
SEED = 7
AREA = 1024 * 1024
MAX_CONTAINERS = 2  # 3 Dec 2026: every style of a request is drawn on ONE GPU (edit_many), so 2 is plenty

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git")
    # torch 2.8: the current transformers no longer loads Qwen2.5-VL (the edit model's text encoder) on 2.5
    .pip_install("torch==2.8.0", "torchvision==0.23.0", index_url="https://download.pytorch.org/whl/cu128")
    .pip_install("git+https://github.com/huggingface/diffusers", "transformers>=4.51", "accelerate", "safetensors",
                 "peft", "pillow", "huggingface_hub[hf_transfer]")
    .env({"HF_HOME": f"{VOL}/hf", "HF_HUB_ENABLE_HF_TRANSFER": "1"})
)
app = modal.App(APP_NAME, image=image)
volume = modal.Volume.from_name("smartfit-qwenhair", create_if_missing=True)


def prompt_for(name: str, traits: str, guide: str = "cutout") -> str:
    shown = ("Image 2 shows a hairstyle on a featureless mannequin head (use only its hair)"
             if guide == "mannequin" else "Image 2 shows only a hairstyle, cut out on a plain grey background")
    return (
        f"{shown}: {name} ({traits}). "
        "Change only the hair of the person in image 1 to this hairstyle. Completely remove and replace the "
        "person's original hair, so none of it remains: also their old fringe or bangs and any loose strands on the "
        "face, unless this style has bangs itself. Keep the person's own natural hair colour from image 1. "
        "The new hair must sit naturally on their head with a realistic hairline. Keep everything else in "
        "image 1 exactly the same: the same face and identity, eyes, nose, mouth, smile, makeup, skin tone, "
        "expression, ears, neck, clothes, background, lighting, camera angle and framing. Do not add or remove "
        "a beard, moustache or stubble: facial hair stays exactly as in image 1. Photorealistic."
    )


def hair_only(png: bytes) -> bytes:
    """The catalog style's hair alone (its alpha is the hair mask) on plain grey: the reference person's
    face was copied onto the user (2 Dec 2026 test: the woman got the reference woman's eyes and smile,
    a clean-shaven man got a beard)."""
    from PIL import Image

    rgba = Image.open(io.BytesIO(png)).convert("RGBA")
    grey = Image.new("RGBA", rgba.size, (200, 200, 200, 255))
    buf = io.BytesIO()
    Image.alpha_composite(grey, rgba).convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def out_size(width: int, height: int) -> tuple[int, int]:
    """The photo's own shape at about AREA pixels, multiples of 32 (the pipeline otherwise made a square
    and reframed the photo)."""
    ar = width / height
    return max(256, round(math.sqrt(AREA * ar) / 32) * 32), max(256, round(math.sqrt(AREA / ar) / 32) * 32)


@app.function(volumes={VOL: volume}, cpu=4, memory=16384, timeout=7200)
def download_weights() -> str:
    from huggingface_hub import hf_hub_download, snapshot_download

    path = snapshot_download(MODEL)
    hf_hub_download(LIGHTNING, LIGHTNING_FILE)
    volume.commit()
    return f"weights in {path} + {LIGHTNING_FILE}"


@app.function(cpu=2, memory=8192, timeout=600)
def check_imports() -> str:
    """CPU: the pipeline and its text encoder import, so a broken image fails here and not on a GPU."""
    import diffusers
    import torch
    import transformers
    from diffusers import QwenImageEditPlusPipeline  # noqa: F401
    from transformers import Qwen2_5_VLForConditionalGeneration  # noqa: F401

    return f"IMPORTS OK torch {torch.__version__} diffusers {diffusers.__version__} transformers {transformers.__version__}"


@app.cls(gpu="H100", volumes={VOL: volume}, memory=98304, timeout=900, scaledown_window=180,
         max_containers=MAX_CONTAINERS)
class QwenHair:
    fast: bool = modal.parameter(default=True)

    @modal.enter()
    def load(self) -> None:
        import time

        import torch
        from diffusers import FlowMatchEulerDiscreteScheduler, QwenImageEditPlusPipeline

        t0 = time.time()
        self.torch = torch
        self.pipe = QwenImageEditPlusPipeline.from_pretrained(MODEL, torch_dtype=torch.bfloat16)
        if self.fast:
            # the Lightning LoRA's own scheduler settings (its model card: shift fixed at log 3)
            self.pipe.scheduler = FlowMatchEulerDiscreteScheduler.from_config({
                "base_image_seq_len": 256, "base_shift": math.log(3), "invert_sigmas": False,
                "max_image_seq_len": 8192, "max_shift": math.log(3), "num_train_timesteps": 1000, "shift": 1.0,
                "shift_terminal": None, "stochastic_sampling": False, "time_shift_type": "exponential",
                "use_beta_sigmas": False, "use_dynamic_shifting": True, "use_exponential_sigmas": False,
                "use_karras_sigmas": False})
            self.pipe.load_lora_weights(LIGHTNING, weight_name=LIGHTNING_FILE)
            self.pipe.fuse_lora()
        self.pipe.to("cuda")
        print(f"Qwen-Image-Edit loaded ({'fast' if self.fast else 'full'}) in {time.time() - t0:.0f} s")

    @modal.method()
    def warm(self) -> str:
        return "ok"

    def _edit(self, person, style_png: bytes, style_name: str, traits: str, guide: str = "cutout") -> dict:
        import time

        from PIL import Image

        t0 = time.time()
        try:
            style = Image.open(io.BytesIO(hair_only(style_png))).convert("RGB")
            width, height = out_size(*person.size)
            steps, cfg = (FAST_STEPS, 1.0) if self.fast else (SLOW_STEPS, SLOW_CFG)
            result = self.pipe(image=[person, style], prompt=prompt_for(style_name, traits, guide), negative_prompt=" ",
                               width=width, height=height, num_inference_steps=steps, true_cfg_scale=cfg,
                               guidance_scale=1.0, generator=self.torch.manual_seed(SEED)).images[0]
            buf = io.BytesIO()
            result.resize(person.size, Image.LANCZOS).save(buf, "JPEG", quality=94)  # the photo's own size
            return {"ok": True, "jpeg": buf.getvalue(), "seconds": round(time.time() - t0, 1)}
        except Exception as exc:  # noqa: BLE001 - the caller reports this style as not drawn
            return {"ok": False, "message": f"{type(exc).__name__}: {exc}"[:300]}

    @modal.method()
    def edit(self, person_jpeg: bytes, style_png: bytes, style_name: str, traits: str, guide: str = "cutout") -> dict:
        """{ok, jpeg (the photo's framing), seconds} or {ok: False, message}. `style_png`: the catalog's RGBA
        cut-out (only its hair is shown to the model) or an extra style's mannequin picture."""
        from PIL import Image

        person = Image.open(io.BytesIO(person_jpeg)).convert("RGB")
        return self._edit(person, style_png, style_name, traits, guide)

    @modal.method()
    def edit_many(self, person_jpeg: bytes, styles: list) -> list:
        """Every style of one request on this one GPU, one after another (~5 s each once loaded): one cold
        start instead of one per style (3 Dec 2026: faster from cold and far fewer Modal credits).
        `styles`: [(style picture bytes, name, traits, guide)]; returns one result per style, in order."""
        from PIL import Image

        person = Image.open(io.BytesIO(person_jpeg)).convert("RGB")
        return [self._edit(person, png, name, traits, guide) for png, name, traits, guide in styles]

    @modal.method()
    def draw(self, image_jpeg: bytes, prompt: str, seed: int = SEED) -> dict:
        """One image edited by a free prompt: {ok, jpeg, seconds}. Used to make the gallery's extra styles
        (scripts/make_gallery_styles.py, 2 Dec 2026): each drawn once on a plain mannequin head."""
        import time

        from PIL import Image

        t0 = time.time()
        try:
            img = Image.open(io.BytesIO(image_jpeg)).convert("RGB")
            width, height = out_size(*img.size)
            steps, cfg = (FAST_STEPS, 1.0) if self.fast else (SLOW_STEPS, SLOW_CFG)
            result = self.pipe(image=[img], prompt=prompt, negative_prompt=" ", width=width, height=height,
                               num_inference_steps=steps, true_cfg_scale=cfg, guidance_scale=1.0,
                               generator=self.torch.manual_seed(seed)).images[0]
            buf = io.BytesIO()
            result.resize(img.size, Image.LANCZOS).save(buf, "JPEG", quality=94)
            return {"ok": True, "jpeg": buf.getvalue(), "seconds": round(time.time() - t0, 1)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"{type(exc).__name__}: {exc}"[:300]}


@app.local_entrypoint()
def setup() -> None:
    print(check_imports.remote())
    print(download_weights.remote())


@app.local_entrypoint()
def check() -> None:
    print(check_imports.remote())


@app.local_entrypoint()
def main(pairs: str, slow: bool = False, out: str = "") -> None:
    """GPU test: every pair at once (one container each), raw drawings (before the paste-back)."""
    import sys

    backend = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(backend))
    from services.hairstyle.catalog import CATALOG_DIR, load_catalog

    styles = {e.id: e for e in load_catalog()}
    out_root = Path(out) if out else backend.parent / "datasets" / "tryon-test-kit" / "hair-qwen-2026-12-02"
    names, args = [], []
    for pair in pairs.split(","):
        person_path, style_id = pair.split("=")
        e = styles[style_id]
        names.append(f"{Path(person_path).parent.name}/{style_id}")
        args.append((Path(person_path).read_bytes(), (CATALOG_DIR / f"{style_id}.png").read_bytes(), e.name, e.traits))
    for name, r in zip(names, QwenHair(fast=not slow).edit.starmap(args)):
        target = out_root / f"{name}.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        if r["ok"]:
            target.write_bytes(r["jpeg"])
            print(name, "ok in", r["seconds"], "s")
        else:
            print(name, "FAILED:", r["message"])
