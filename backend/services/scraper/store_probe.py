"""Checks a candidate store before it joins shared/feed_brands.py (29 Nov 2026).

robots.txt must allow /products.json, and page 1 of the feed must hold Shopify products. Returns
how many products and what kinds (taxonomy.subcategory_of) and which genders the tags name, so the
store's `audience` can be set. Reads only public product data; nothing is stored. Run locally with
scripts/check_store_feed.py, or from the cloud (this PC gets HTTP 429) with
`modal run services/scraper/modal_app.py::probe --urls https://a.pk,https://b.com`.
"""

from __future__ import annotations

import collections
import re

import httpx

from services.scraper.polite import PoliteClient
from shared.taxonomy import subcategory_of

_MEN = re.compile(r"\b(men|mens|man|male|gents?|boys?)\b")
_WOMEN = re.compile(r"\b(women|womens|woman|ladies|female|girls?)\b")


async def probe_store(client: PoliteClient, base: str) -> dict:
    url = base.rstrip("/") + "/products.json?limit=250"
    try:
        if not await client.allowed(url):
            return {"base": base, "ok": False, "why": "robots.txt does not allow the feed"}
        res = await client.get(url)
    except Exception as e:  # noqa: BLE001 - a report, not a crash
        return {"base": base, "ok": False, "why": f"no answer ({type(e).__name__})"}
    if res.status_code != 200:
        return {"base": base, "ok": False, "why": f"HTTP {res.status_code}"}
    try:
        products = res.json().get("products", [])
    except ValueError:
        return {"base": base, "ok": False, "why": "not a Shopify feed"}
    kinds: collections.Counter = collections.Counter()
    genders: collections.Counter = collections.Counter()
    for p in products:
        tags = p.get("tags")
        tags = tags if isinstance(tags, list) else str(tags or "").split(",")
        kinds[subcategory_of(p.get("title", ""), p.get("product_type"), tags) or "other"] += 1
        blob = f"{p.get('title', '')} {p.get('product_type', '')} {' '.join(tags)}".lower()
        genders["men" if _MEN.search(blob) else "women" if _WOMEN.search(blob) else "unsaid"] += 1
    return {"base": base, "ok": bool(products), "count": len(products),
            "kinds": dict(kinds.most_common(10)), "genders": dict(genders),
            "why": "" if products else "feed is empty"}


async def probe_many(bases: list[str]) -> list[dict]:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as http:
        client = PoliteClient(http)
        return [await probe_store(client, b) for b in bases]
