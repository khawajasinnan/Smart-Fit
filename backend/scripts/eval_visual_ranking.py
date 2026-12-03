"""Before / after FashionCLIP in the app's ranking (1 Dec 2026): the real recommendation code on the real
catalog, with the picture weight off (the learned models alone) and on, for a fixed set of requests.

    .venv-cpu\\Scripts\\python scripts\\eval_visual_ranking.py OUT_DIR [--weight 0.3]

Writes OUT_DIR/summary.txt (per request: how many of the top 8 changed, how many top-8 pictures FashionCLIP
had) and one sheet per request (top 8 before above, top 8 after below) to judge by eye. Nothing is saved
anywhere else; the store live-check is off so the stores aren't asked.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import sys
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.config import settings  # noqa: E402

settings.fashionclip_autoload = False
settings.live_check_enabled = False
settings.fashionclip_app_shadow_enabled = False

from services.recommendation import main as rec  # noqa: E402
from services.recommendation.embeddings import FashionClip  # noqa: E402
from shared.catalog_store import load_products  # noqa: E402
from shared.schemas.recommendation import ScrapeRecommendRequest, UserProfileInput  # noqa: E402

MAN = UserProfileInput(gender="Male", height_cm=175, weight_kg=72, chest_cm=96, waist_cm=82, skin_tone="Medium",
                       style_preferences=["Casual", "Ethnic"], body_type="Rectangle")
WOMAN = UserProfileInput(gender="Female", height_cm=162, weight_kg=56, chest_cm=86, waist_cm=70, hip_cm=94,
                         skin_tone="Light", style_preferences=["Ethnic", "Minimalist"], body_type="Hourglass")
REQUESTS = [
    (MAN, "black kurta for eid"), (MAN, "white shalwar kameez for jummah"), (MAN, "printed casual shirt"),
    (MAN, "oversized graphic t-shirt"), (MAN, "navy waistcoat for a wedding"), (MAN, "joggers for the gym"),
    (WOMAN, "pastel embroidered lawn suit"), (WOMAN, "floral printed kurti for college"),
    (WOMAN, "red outfit for mehndi"), (WOMAN, "black abaya"), (WOMAN, "wide leg jeans"),
    (WOMAN, "minimal white top for office"),
]
THUMB = (120, 160)


async def thumb(client: httpx.AsyncClient, url: str | None) -> Image.Image:
    try:
        r = await client.get(url or "", timeout=20)
        return Image.open(io.BytesIO(r.content)).convert("RGB").resize(THUMB)
    except Exception:  # noqa: BLE001
        return Image.new("RGB", THUMB, (220, 220, 220))


async def main_async(out: Path, weight: float) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rec._client = httpx.AsyncClient(timeout=60, follow_redirects=True)
    await rec._reload_catalog()
    embedder = FashionClip()
    rec._embedder = embedder
    cache = rec._index._read_cache()
    products = {p.product_id: p for p in await load_products(rec._client)}
    ids = [pid for pid in cache if pid in products and cache[pid][1] == embedder.model_name]
    rec._index.products = {pid: products[pid] for pid in ids}
    rec._index.ids = ids
    rec._index.matrix = np.stack([cache[pid][2] for pid in ids]) if ids else np.zeros((0, 512), np.float32)
    lines = [f"catalog {len(products)}, pictures indexed {len(ids)}, weight {weight}", ""]
    changed_total = 0
    for n, (profile, message) in enumerate(REQUESTS):
        body = ScrapeRecommendRequest(profile=profile, user_message=message, max_products=8)
        settings.fashionclip_ranking_weight = 0.0
        before = (await rec.recommend_products(body)).products
        settings.fashionclip_ranking_weight = weight
        after = (await rec.recommend_products(body)).products
        b, a = [p.id for p in before], [p.id for p in after]
        moved = len(set(a) - set(b)) + sum(1 for i in range(min(len(a), len(b))) if a[i] != b[i] and a[i] in b)
        with_pic = sum(1 for p in after if p.visual_score is not None and p.id in rec._index.products)
        changed_total += moved > 0
        lines.append(f"{message!r:42} new in top 8: {len(set(a) - set(b))}, reordered: {moved}, "
                     f"top-8 with a picture vector: {with_pic}/{len(after)}")
        sheet = Image.new("RGB", (THUMB[0] * 8, THUMB[1] * 2 + 40), "white")
        draw = ImageDraw.Draw(sheet)
        draw.text((4, 2), f"{message}  (top: before, bottom: after, weight {weight})", fill="black")
        for row, items in enumerate((before, after)):
            pics = await asyncio.gather(*(thumb(rec._client, p.image_url) for p in items[:8]))
            for i, (p, img) in enumerate(zip(items[:8], pics)):
                sheet.paste(img, (i * THUMB[0], 20 + row * (THUMB[1] + 20)))
                label = f"{p.match_score}" + (f" v{p.visual_score:.2f}" if p.visual_score is not None else "")
                draw.text((i * THUMB[0] + 3, 20 + row * (THUMB[1] + 20) + THUMB[1] + 2), label, fill="black")
        sheet.save(out / f"{n:02d}_{message.replace(' ', '_')[:40]}.jpg", quality=85)
    lines += ["", f"requests whose top 8 changed: {changed_total}/{len(REQUESTS)}"]
    (out / "summary.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    await rec._client.aclose()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--weight", type=float, default=0.3)
    a = ap.parse_args()
    asyncio.run(main_async(Path(a.out), a.weight))


if __name__ == "__main__":
    main()
