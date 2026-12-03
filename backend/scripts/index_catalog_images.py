"""FashionCLIP picture vectors for the WHOLE catalog (1 Dec 2026: only Outfitters and Breakout were indexed,
627 of 29,371 products, so FashionCLIP could not take part in the app's recommendations).

    .venv-cpu\\Scripts\\python scripts\\index_catalog_images.py [--limit N]

Resumable: vectors already in the cache (same picture, same model) are kept; progress is saved every
1,000 pictures, so stopping and starting again loses at most that many. The recommendation service reads
the same file (settings.embedding_cache_path) when it starts. A picture that can't be downloaded is
skipped (it is tried again on the next run). Uses the CPU: about 5 pictures a second plus downloads.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.catalog_store import load_products  # noqa: E402
from shared.config import settings  # noqa: E402
from services.recommendation.catalog_index import CatalogIndex, fetch_image, small_image_url  # noqa: E402
from services.recommendation.embeddings import FashionClip  # noqa: E402

DOWNLOADS = 24  # at once


RETRY_WAITS = (2.0, 6.0)  # seconds before the 2nd and 3rd try of a failed download
BATCH = 32  # pictures per embedding call
SAVE_EVERY = 1000


async def run(limit: int | None, downloads: int = DOWNLOADS) -> None:
    index = CatalogIndex(Path(settings.embedding_cache_path))
    cache = index._read_cache()
    embedder = FashionClip()
    async with httpx.AsyncClient(timeout=30, follow_redirects=True,
                                 headers={"User-Agent": settings.scraper_user_agent}) as client:
        catalog = await load_products(client)
        todo = [p for p in catalog
                if p.product_id not in cache or cache[p.product_id][0] != p.image_url
                or cache[p.product_id][1] != embedder.model_name]
        if limit:
            todo = todo[:limit]
        print(f"catalog {len(catalog)}, already indexed {len(catalog) - len(todo)}, to do {len(todo)}", flush=True)
        sem = asyncio.Semaphore(downloads)

        async def load(p):
            async with sem:
                # the CDN throttles many downloads at once (1 Dec 2026: 2 in 3 failed at 24 at a time): wait
                # and try again, then skip (a later run tries it again)
                for wait in (*RETRY_WAITS, None):
                    try:
                        return p, await fetch_image(client, small_image_url(p.image_url))
                    except Exception:  # noqa: BLE001
                        if wait is None:
                            return p, None
                        await asyncio.sleep(wait)

        started, done, failed, since_save = time.time(), 0, 0, 0
        pending = asyncio.ensure_future(asyncio.gather(*(load(p) for p in todo[:BATCH])))
        for start in range(0, len(todo), BATCH):
            loaded = await pending
            nxt = todo[start + BATCH:start + 2 * BATCH]
            if nxt:  # download the next batch while this one is embedded
                pending = asyncio.ensure_future(asyncio.gather(*(load(p) for p in nxt)))
            ok = [(p, img) for p, img in loaded if img is not None]
            failed += len(loaded) - len(ok)
            if ok:
                vectors = await asyncio.to_thread(embedder.embed_images, [img for _, img in ok])
                for (p, _), vec in zip(ok, vectors):
                    cache[p.product_id] = (p.image_url, embedder.model_name, vec)
            done += len(loaded)
            since_save += len(loaded)
            if since_save >= SAVE_EVERY or start + BATCH >= len(todo):
                index._write_cache(cache)
                since_save = 0
                rate = done / max(1.0, time.time() - started)
                left = (len(todo) - done) / max(rate, 1e-6) / 60
                print(f"{done}/{len(todo)} done, {failed} pictures failed, {rate:.1f}/s, about {left:.0f} min left",
                      flush=True)
    print(f"finished: {len(cache)} products indexed", flush=True)


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=None, help="only this many new pictures (a trial)")
    ap.add_argument("--downloads", type=int, default=DOWNLOADS, help="downloads at once (fewer if many fail)")
    a = ap.parse_args()
    asyncio.run(run(a.limit, a.downloads))


if __name__ == "__main__":
    main()
