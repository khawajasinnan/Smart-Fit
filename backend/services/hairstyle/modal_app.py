"""SmartFit hairstyle previews on a Modal GPU: HairFastGAN (spec §23.27).

Realistic hair transfer (AIRI, NeurIPS 2024; code MIT, weights built on
StyleGAN2/FFHQ: non-commercial research use — fine for this FYP). Given the
user's face photo and the photo a catalog hairstyle was taken from (a
CelebA-HQ image), it redraws the user's hair in that style: the user's own
hair is replaced, whatever its length, and face and background are kept.

Runs on Modal only (`pip install modal`, `modal token new`); nothing here is
imported by the CPU services. One-time setup, from the repository root:

    modal run backend/services/hairstyle/modal_app.py::download_weights      # ~7.8 GB into a Volume
    python backend/scripts/upload_hairstyle_refs.py                          # the 80 reference photos
    modal run backend/services/hairstyle/modal_app.py::prepare_refs          # align them once (FFHQ crop)
    modal deploy backend/services/hairstyle/modal_app.py

Smoke test:  modal run backend/services/hairstyle/modal_app.py::smoke --face me.jpg --style <catalog id>

Per call (services/hairstyle/main.py): the user's photo as JPEG + the catalog
ids to render. The face is aligned once (FFHQ-style 1024 crop, dlib), then each
style is one HairFast swap with the pre-aligned reference as both shape and
colour. Returns the aligned original (for before/after) and one JPEG per style.
"""

from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

import modal

APP_NAME = "smartfit-hairstyle"
REPO = "https://github.com/AIRI-Institute/HairFastGAN.git"
REPO_COMMIT = "49e98019c9243d1991c19d45764fc3340a498de2"  # pinned 18 Nov 2026
HF_REPO = "AIRI-Institute/HairFastGAN"
HF_REVISION = "47855f8ea72b02294649385211a1ae1fd7dcb58e"  # pinned 18 Nov 2026

WEIGHTS = "/weights"  # Modal Volume
HF_DIR = f"{WEIGHTS}/hairfast"
REFS_RAW = f"{WEIGHTS}/refs_raw"  # uploaded CelebA-HQ photos, <style id>.jpg
REFS = f"{WEIGHTS}/refs"  # aligned 1024 PNGs, <style id>.png
CODE = "/opt/hairfast"

GPU = os.environ.get("SMARTFIT_HAIR_GPU", "A10G")
MAX_CONTAINERS = int(os.environ.get("SMARTFIT_HAIR_MAX_CONTAINERS", "2"))
JPEG_QUALITY = 95
OUT_SIZE = 1024  # the aligned crop's size, sent only when pasting back failed (the model works at 1024)
# before/after: a 3:4 head-and-shoulders crop of the user's photo, at most this tall (24 Nov 2026: 1280
# from a photo shrunk to 1280 gave previews about 470 px wide; the photo now comes at up to 2400 px)
MAX_SIDE = 1600

image = (
    modal.Image.from_registry("nvidia/cuda:11.8.0-cudnn8-devel-ubuntu22.04", add_python="3.11")
    .apt_install("git", "cmake", "build-essential", "ninja-build", "libgl1", "libglib2.0-0")
    # Modal images need Python >= 3.11, so torch 2.0.1 (the README asks for 1.13.1+)
    .pip_install("torch==2.0.1+cu118", "torchvision==0.15.2+cu118",
                 extra_index_url="https://download.pytorch.org/whl/cu118")
    .run_commands(
        f"git clone {REPO} {CODE} && git -C {CODE} checkout {REPO_COMMIT}",
        # Pillow 10 removed Image.ANTIALIAS, which the aligner uses; headless OpenCV; no telemetry packages;
        # torch is installed above with CUDA
        f"sed -i -e 's/^Pillow==.*/Pillow==9.5.0/' -e 's/^opencv-python==/opencv-python-headless==/' "
        f"-e '/^wandb/d' -e '/^sentry-sdk/d' -e '/^torch==/d' -e '/^torchvision==/d' -e '/^clip @/d' -e '/^dlib==/d' "
        f"{CODE}/requirements.txt",
        # OpenAI CLIP's old setup.py needs pkg_resources (gone from new setuptools): build it on its own
        "pip install 'setuptools<70' wheel cmake==3.29.6",
        # dlib's setup needs the cmake Python package, which pip's isolated build can't see
        "pip install --no-build-isolation dlib==19.24.1",
        "pip install --no-build-isolation "
        "'clip @ git+https://github.com/openai/CLIP.git@a1d071733d7111c9c014f024669f959182114e33'",
        f"pip install -r {CODE}/requirements.txt",
        "pip install huggingface_hub==0.25.2 ninja==1.11.1.1",
        # LaMa for the wall where the old hair was (22 Nov 2026): spandrel's loader only, torch kept as it is
        "pip install --no-deps spandrel==0.4.0 && pip install 'safetensors>=0.4' einops typing-extensions",
    )
    .env({
        "PYTHONUNBUFFERED": "1",
        # StyleGAN2's CUDA ops are compiled on first use: cache them on the Volume
        "TORCH_EXTENSIONS_DIR": f"{WEIGHTS}/torch_extensions",
        "TORCH_CUDA_ARCH_LIST": "7.5;8.0;8.6",
    })
    # only the hair changes: the new hair is pasted back onto the user's own photo (paste_back.py)
    .add_local_file(Path(__file__).parent / "paste_back.py", "/opt/smartfit/paste_back.py")
)

volume = modal.Volume.from_name("smartfit-hairstyle-weights", create_if_missing=True)

# LaMa (big-lama, Apache-2.0), the same weights-only file as the try-on (tryon/modal_app.py LAMA):
#   modal volume put smartfit-hairstyle-weights backend/data/lama/big-lama.safetensors /lama/big-lama.safetensors
LAMA = f"{WEIGHTS}/lama/big-lama.safetensors"
LAMA_SHA256 = "326ae1889b92d07c8819c35eaf561f8b290d057536eeb12524b72997f31005ec"
app = modal.App(APP_NAME, image=image)


def _enter_repo() -> None:
    """Run from the repo with its pretrained_models/ pointing at the Volume."""
    os.chdir(CODE)
    if CODE not in sys.path:
        sys.path.insert(0, CODE)
    link = Path(CODE) / "pretrained_models"
    if not link.exists():
        link.symlink_to(f"{HF_DIR}/pretrained_models")


@app.function(volumes={WEIGHTS: volume}, timeout=3 * 3600, cpu=4, memory=8192)
def download_weights() -> dict:
    from huggingface_hub import snapshot_download

    t0 = time.time()
    snapshot_download(HF_REPO, revision=HF_REVISION, local_dir=HF_DIR, allow_patterns=["pretrained_models/**"])
    volume.commit()
    files = sorted(str(p.relative_to(HF_DIR)) for p in Path(HF_DIR).rglob("*") if p.is_file())
    return {"files": files, "seconds": round(time.time() - t0)}


@app.function(volumes={WEIGHTS: volume}, timeout=3600, cpu=4, memory=8192)
def prepare_refs() -> dict:
    """Align every uploaded reference photo once (FFHQ crop, 1024)."""
    _enter_repo()
    from utils.shape_predictor import align_face
    from PIL import Image

    Path(REFS).mkdir(parents=True, exist_ok=True)
    done, failed = [], {}
    for raw in sorted(Path(REFS_RAW).glob("*.jpg")):
        try:
            aligned = align_face([Image.open(raw).convert("RGB")], return_tensors=False)[0]
            aligned.save(Path(REFS) / f"{raw.stem}.png")
            done.append(raw.stem)
        except Exception as exc:  # noqa: BLE001 — report per photo
            failed[raw.stem] = f"{type(exc).__name__}: {exc}"[:200]
    volume.commit()
    return {"aligned": len(done), "failed": failed}


@app.function(volumes={WEIGHTS: volume}, timeout=600)
def probe() -> dict:
    """Diagnostics: the aligner's and swap's real signatures."""
    _enter_repo()
    import inspect

    from utils import shape_predictor

    def grep(path: str, words: tuple[str, ...]) -> list[str]:
        lines = Path(CODE, path).read_text(encoding="utf-8", errors="replace").splitlines()
        return [f"{i + 1}: {line}" for i, line in enumerate(lines) if any(w in line for w in words)][:80]

    return {"align_face": inspect.getsource(shape_predictor.align_face)[:4000],
            "get_landmark": inspect.getsource(shape_predictor.get_landmark)[:1500]
            if hasattr(shape_predictor, "get_landmark") else None,
            "hair_swap": grep("hair_swap.py", ("self.", "def ", "import")),
            "alignment": grep("models/Alignment.py", ("seg", "hair", "== ", "import", "def ")),
            "alignment_init": Path(CODE, "models/Alignment.py").read_text(encoding="utf-8").splitlines()[19:44],
            "net_seg": grep("models/Net.py", ("seg", "def ", "BiSeNet", "interpolate", "argmax", "return")),
            "landmarks_from_tensors": inspect.getsource(shape_predictor.get_landmark_from_tensors)[:2000],
            "net_top": Path(CODE, "models/Net.py").read_text(encoding="utf-8").splitlines()[:20],
            "get_segmentation": Path(CODE, "models/Net.py").read_text(encoding="utf-8").splitlines()[105:118],
            "refs": len(list(Path(REFS).glob("*.png"))) if Path(REFS).exists() else 0}


@app.cls(gpu=GPU, volumes={WEIGHTS: volume}, timeout=600, scaledown_window=300, max_containers=MAX_CONTAINERS)
class HairFast:
    @modal.enter()
    def load(self) -> None:
        _enter_repo()
        import torch
        from hair_swap import HairFast as Model
        from hair_swap import get_parser

        t0 = time.time()
        self.torch = torch
        self.model = Model(get_parser().parse_args([]))
        import dlib
        import torchvision.transforms as T

        sys.path.insert(0, "/opt/smartfit")
        import paste_back

        self.paste_back = paste_back
        self.predictor = dlib.shape_predictor("pretrained_models/ShapeAdaptor/shape_predictor_68_face_landmarks.dat")
        self.to_bisenet = T.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225))  # as models/Alignment.py
        self.lama = None
        try:
            import hashlib

            if Path(LAMA).exists() and hashlib.sha256(Path(LAMA).read_bytes()).hexdigest() == LAMA_SHA256:
                from safetensors.torch import load_file
                from spandrel import ModelLoader

                self.lama = ModelLoader().load_from_state_dict(load_file(LAMA)).model.cuda().eval()
            else:
                print("LaMa weights missing or changed: the old hair is rebuilt with Telea.")
        except Exception as exc:  # noqa: BLE001 — Telea still works
            print(f"LaMa not loaded ({type(exc).__name__}: {exc}): Telea instead")
        volume.commit()  # first start writes the PCA file and compiled ops: keep them
        print(f"HairFast loaded in {time.time() - t0:.0f} s")

    @modal.method()
    def warm(self) -> str:
        return "ok"

    @staticmethod
    def _unit(tensor):
        """A (3, H, W) image tensor in 0..1, whatever range the model gave."""
        t = tensor.detach().float().cpu()
        while t.dim() > 3:
            t = t[0]
        if t.max() > 1.5:  # 0..255
            t = t / 255.0
        elif t.min() < -0.01:  # -1..1
            t = (t + 1) / 2
        return t.clamp(0, 1)

    def _to_jpeg(self, tensor) -> bytes:
        from PIL import Image

        arr = (self._unit(tensor).permute(1, 2, 0).numpy() * 255).round().astype("uint8")
        img = Image.fromarray(arr).resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=JPEG_QUALITY)
        return buf.getvalue()

    def _labels(self, unit):
        """HairFast's own face parsing of an aligned picture (0..1, (3, H, W)), CelebA labels at its
        size (0 = background, 13 = hair)."""
        import torch.nn.functional as F
        from models.Net import get_segmentation

        with self.torch.no_grad():
            m = get_segmentation(self.to_bisenet(unit[None]).cuda(), resize=False)  # 512, not 256
        if isinstance(m, (tuple, list)):
            m = m[0]
        m = m.float()
        while m.dim() < 4:
            m = m.unsqueeze(0)
        m = F.interpolate(m[:, :1], size=tuple(unit.shape[-2:]), mode="nearest")[0, 0]
        return m.cpu().numpy().astype("uint8")

    def _quad(self, photo):
        """The aligned crop's square in the photo, from the same dlib landmarks align_face uses."""
        from utils.shape_predictor import get_landmark_from_tensors

        _, lms = get_landmark_from_tensors([photo], self.predictor)
        return self.paste_back.ffhq_quad(lms[0])

    def _inpaint(self, rgb, mask):
        """LaMa on the GPU: RGB uint8 + mask (nonzero = rebuild), multiples of 8."""
        import numpy as np

        torch = self.torch
        x = torch.from_numpy(np.asarray(rgb, dtype=np.float32) / 255).permute(2, 0, 1)[None].cuda()
        m = torch.from_numpy((np.asarray(mask) > 0).astype(np.float32))[None, None].cuda()
        with torch.no_grad():
            y = self.lama(x, m).clamp(0, 1)
        return (y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8)

    def _aligned_generated(self, jpeg: bytes | None, keep: dict):
        """A Qwen drawing as HairFast's output would be: the 1024 face-aligned square (a 0..1 tensor), cut
        from it by its OWN face landmarks (Qwen reframes the picture); plus the whole drawing moved into
        the photo's frame and its parsing (what to show where the old hair goes, paste_back.compose
        `fill`). (None, None, None) when it has no findable face: HairFast draws this style."""
        if not jpeg:
            return None, None, None
        import cv2
        import numpy as np
        from PIL import Image
        from torchvision.transforms.functional import to_tensor

        pb = self.paste_back
        try:
            img = Image.open(io.BytesIO(jpeg)).convert("RGB")
            arr = np.asarray(img)
            gq = self._quad(img)
            aligned = cv2.warpAffine(arr, pb.aligned_to_photo(gq), (1024, 1024),
                                     flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            # drawing -> photo through the shared aligned frame (photo = A_p . aligned, drawing = A_g . aligned)
            a_p = np.vstack([pb.aligned_to_photo(keep["quad"]), [0, 0, 1]])
            a_g = np.vstack([pb.aligned_to_photo(gq), [0, 0, 1]])
            h, w = keep["photo"].shape[:2]
            fill = cv2.warpAffine(arr, (a_p @ np.linalg.inv(a_g))[:2], (w, h), flags=cv2.INTER_LANCZOS4,
                                  borderMode=cv2.BORDER_REPLICATE)
            # its parsing in the photo's frame, from a wide look (its shoulders and long hair too)
            far = pb.scale_quad(keep["quad"], 2.8)
            far_img = cv2.warpAffine(fill, pb.aligned_to_photo(far), (1024, 1024),
                                     flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            fill_labels = pb.to_photo(self._labels(to_tensor(far_img)), far, (w, h), nearest=True)
            return to_tensor(aligned), fill, fill_labels
        except Exception as exc:  # noqa: BLE001
            print(f"Qwen drawing not lined up ({type(exc).__name__}: {exc}): HairFast draws this style")
            return None, None, None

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
               full_frame: bool = False, replay: bool = False, generated: dict | None = None) -> dict:
        """{"ok", "original": jpeg, "previews": {id: jpeg}, "failed": {id: reason}} or an error.

        keep_colour: the cut from the reference, the colour from the user's own hair
        (what a haircut decision needs); False = the reference's colour too.
        full_frame: the whole photo back instead of a head-and-shoulders crop (a window cut from a
        full-body try-on picture, laid back into it by the service: services/hairstyle/full_body.py).
        replay: also "replay": an .npz of everything paste_back.compose was given, per style, so the
        laying-in can be changed and tried again on a PC (scripts/hair_replay.py; 25 Nov 2026).
        generated: {style id: JPEG} drawn by Qwen-Image-Edit (qwen_hair_app.py, 2 Dec 2026): for those
        styles HairFast doesn't draw; the Qwen picture is lined up face to face with the photo (its own
        dlib landmarks: Qwen reframes the picture) and only its new hair is laid on the photo, as HairFast's."""
        from PIL import Image
        from torchvision.transforms.functional import to_tensor
        from utils.shape_predictor import align_face

        import numpy as np

        t0 = time.time()
        photo = Image.open(io.BytesIO(face_jpeg)).convert("RGB")
        try:
            face = align_face([photo], return_tensors=False)[0]
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error_code": "NO_FACE", "message": f"{type(exc).__name__}: {exc}"[:200]}
        face_t = to_tensor(face)
        pb = self.paste_back
        # 21 Nov 2026: only the hair changes, on the user's own photo at its own resolution (paste_back.py)
        keep = None
        try:
            import cv2

            quad = self._quad(photo)
            photo_arr = np.asarray(photo)
            # a 1.6x wider look at the photo finds all the old hair, also above the model's square
            wide = pb.scale_quad(quad, 1.6)
            wide_img = cv2.warpAffine(photo_arr, pb.aligned_to_photo(wide), (1024, 1024),
                                      flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            photo_labels = pb.to_photo(self._labels(to_tensor(wide_img)), wide, photo.size, nearest=True)
            # 25 Nov 2026: long hair lying on the shoulders and chest is beyond even that look, so it stayed
            # under a new style; a 2.8x look finds it (only where the closer look saw nothing)
            far = pb.scale_quad(quad, 2.8)
            far_img = cv2.warpAffine(photo_arr, pb.aligned_to_photo(far), (1024, 1024),
                                     flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
            far_labels = pb.to_photo(self._labels(to_tensor(far_img)), far, photo.size, nearest=True)
            photo_labels = pb.join_far_hair(photo_labels, far_labels)
            face_labels = self._labels(self._unit(face_t))
            box = (0, 0, photo.size[0], photo.size[1]) if full_frame else pb.head_box(quad, photo.size)
            keep = {"quad": quad, "photo": photo_arr, "box": box,
                    "old_hair": face_labels == pb.HAIR, "photo_labels": photo_labels,
                    "face": np.asarray(face.convert("RGB")), "face_labels": face_labels}
            # the wall where the old hair was, rebuilt once (LaMa; Telea if it isn't loaded)
            try:
                keep["plate"] = pb.rebuild_background(photo_arr, photo_labels,
                                                      inpaint=self._inpaint if self.lama is not None else None)
            except Exception as exc:  # noqa: BLE001
                print(f"LaMa rebuild failed ({type(exc).__name__}: {exc}): Telea instead")
                keep["plate"] = None
        except Exception as exc:  # noqa: BLE001 — then the aligned crop is sent as before
            print(f"paste back off: {type(exc).__name__}: {exc}")
        if full_frame and keep is None:  # an aligned crop can't be laid back into a full-body picture
            return {"ok": False, "error_code": "GPU_ERROR", "message": "The hair couldn't be placed on this picture."}
        previews, failed = {}, {}
        saved: dict = {}
        if replay and keep is not None:
            saved.update({k: v for k, v in keep.items() if v is not None and k != "box"})
            saved["box"] = np.array(keep["box"])
        for sid in style_ids:
            ref_path = Path(REFS) / f"{sid}.png"
            # a style the AI (Qwen) drew needs no reference here (the gallery's extra styles have none)
            if not ref_path.exists() and not (generated and sid in generated):
                failed[sid] = "reference not prepared"
                continue
            try:
                out, fill, fill_labels = (self._aligned_generated(generated.get(sid), keep)
                                          if generated and keep is not None else (None, None, None))
                if out is None:
                    if not ref_path.exists():
                        failed[sid] = "the AI drawing couldn't be lined up"
                        continue
                    ref_t = to_tensor(Image.open(ref_path).convert("RGB"))
                    with self.torch.no_grad():
                        out = self.model.swap(face_t, ref_t, face_t if keep_colour else ref_t, align=False)
                    if isinstance(out, (tuple, list)):
                        out = out[0]
                if keep is not None:  # the new hair on the user's own photo; everything else untouched
                    unit = self._unit(out)
                    aligned = (unit.permute(1, 2, 0).numpy() * 255).round().astype("uint8")
                    gen_labels = self._labels(unit)
                    if replay:
                        saved[f"{sid}__aligned"], saved[f"{sid}__labels"] = aligned, gen_labels
                        if fill is not None:
                            saved[f"{sid}__fill"], saved[f"{sid}__fill_labels"] = fill, fill_labels
                    pasted = pb.compose(keep["photo"], aligned, keep["quad"], gen_labels, keep["old_hair"],
                                        keep["photo_labels"], plate=keep["plate"], original_aligned=keep["face"],
                                        orig_labels=keep["face_labels"], fill=fill, fill_labels=fill_labels)
                    x0, y0, x1, y1 = keep["box"]
                    previews[sid] = self._jpeg(pasted[y0:y1, x0:x1])
                else:
                    previews[sid] = self._to_jpeg(out)
            except Exception as exc:  # noqa: BLE001 — one bad style must not lose the others
                failed[sid] = f"{type(exc).__name__}: {exc}"[:200]
        if keep is not None:  # the same crop before and after, so the comparison lines up
            x0, y0, x1, y1 = keep["box"]
            original = self._jpeg(keep["photo"][y0:y1, x0:x1])
        else:
            original = self._to_jpeg(face_t)
        extra = {}
        if keep is not None and pb.hair_over_clothes(keep["photo_labels"]):
            extra["notes"] = ["own_hair_over_clothes"]
        if replay and saved:
            rb = io.BytesIO()
            np.savez_compressed(rb, **saved)
            extra["replay"] = rb.getvalue()
        return {**extra, "ok": bool(previews), "original": original, "previews": previews, "failed": failed,
                "kept": keep is not None, "seconds": round(time.time() - t0, 1),
                **({} if previews else {"error_code": "GPU_ERROR", "message": "No preview could be made."})}


@app.local_entrypoint()
def smoke(face: str, style: str = "", out: str = "hairfast_smoke", reference_colour: bool = False,
          full_frame: bool = False, replay: bool = False) -> None:
    ids = [s for s in style.split(",") if s]
    t0 = time.time()
    result = HairFast().render.remote(Path(face).read_bytes(), ids, keep_colour=not reference_colour,
                                      full_frame=full_frame, replay=replay)
    print({k: v for k, v in result.items() if k not in ("original", "previews", "replay")}, f"{time.time() - t0:.0f} s")
    Path(out).mkdir(exist_ok=True)
    if result.get("replay"):
        (Path(out) / "replay.npz").write_bytes(result["replay"])
    if result.get("original"):
        (Path(out) / "original.jpg").write_bytes(result["original"])
    for sid, jpeg in (result.get("previews") or {}).items():
        (Path(out) / f"{sid}.jpg").write_bytes(jpeg)


@app.local_entrypoint()
def show_probe(out: str = "") -> None:
    """Print (or save) the probe's findings: modal run ...::show_probe --out probe.json"""
    import json

    text = json.dumps(probe.remote(), indent=1)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        print(text)
