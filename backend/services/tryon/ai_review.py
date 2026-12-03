"""NVIDIA's vision model checks each finished try-on picture (2 Dec 2026, the user's choice).

IDM-VTON on Modal still makes the picture; this only LOOKS at it next to the product photo and names
clear, visible faults from a fixed list. Each fault becomes an accuracy note the app already shows
("Why this picture may be less exact"). Never blocks a try-on: no key, an error, a timeout or an
unreadable answer simply means no check (an empty list).
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re

import httpx
from PIL import Image

from shared import nvidia_client
from shared.config import settings

logger = logging.getLogger("smartfit.tryon.review")

# code -> what the model is asked to look for (the user-facing text is in main.ACCURACY_NOTES)
CHECKS = {
    "check_garment": "the clothing on the person clearly has a different colour, pattern or print than the "
                     "product photo",
    "check_shape": "the garment clearly has a different length or cut than the product photo: a short top or "
                   "polo drawn down to the knees like a long kameez or dress, a long kurta drawn short, or "
                   "short sleeves drawn long (or long sleeves drawn short)",
    "check_body": "the person's body looks wrong: extra or missing fingers, hands or arms, a twisted or "
                  "melted face, or limbs at impossible angles",
    "check_old_clothes": "pieces of the person's previous clothes still show where the new garment should be "
                         "(a different-coloured sleeve, collar or hem sticking out)",
    "check_artifacts": "obvious smears, blurry blotches, holes or broken patches in the picture",
}

PROMPT = (
    "You check virtual try-on pictures for a clothing app. Image 1 is the PRODUCT photo. Image 2 is the "
    "TRY-ON result: a person who should be wearing that product.\n"
    "Report a problem ONLY if it is clearly visible and a shopper would notice it. Small differences in "
    "lighting, fit, wrinkles, how the garment drapes, or a slightly different shade are NOT problems. "
    "Logo or small text being unreadable is NOT a problem.\n"
    "Possible problems:\n"
    + "\n".join(f"- {code}: {text}" for code, text in CHECKS.items())
    + '\nAnswer with JSON only, no other text: {"problems": ["code", ...]} and an empty list if the '
    "picture looks right."
)


def _jpeg_b64(jpeg: bytes, side: int = 768) -> str:
    """Smaller copies for the check: enough to see faults, far less to upload."""
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def parse_problems(text: str) -> list[str]:
    """The known codes in the model's answer, each once, in the CHECKS order. Anything else is ignored."""
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return []
    try:
        found = json.loads(match.group(0)).get("problems") or []
    except (ValueError, AttributeError):
        return []
    found = {str(p).strip() for p in found if isinstance(p, str)}
    return [code for code in CHECKS if code in found]


async def review(client: httpx.AsyncClient, garment_jpeg: bytes, result_jpeg: bytes) -> list[str]:
    if not (settings.nvidia_tryon_review and nvidia_client.configured() and garment_jpeg and result_jpeg):
        return []
    try:
        messages = [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            nvidia_client.image_part("image/jpeg", _jpeg_b64(garment_jpeg, 512)),
            nvidia_client.image_part("image/jpeg", _jpeg_b64(result_jpeg)),
        ]}]
        answer = await nvidia_client.chat_completion(
            client, messages, max_tokens=200, temperature=0.0, timeout=settings.nvidia_review_timeout_seconds)
    except nvidia_client.NvidiaError as exc:
        logger.info("try-on check skipped: NVIDIA %s %s", exc.status, exc)
        return []
    except (OSError, ValueError) as exc:  # an unreadable picture
        logger.info("try-on check skipped: %s", type(exc).__name__)
        return []
    problems = parse_problems(answer)
    if problems:
        logger.info("try-on check found: %s", ", ".join(problems))
    return problems
