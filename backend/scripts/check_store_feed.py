"""Checks candidate stores before they join shared/feed_brands.py (29 Nov 2026).

For each base URL, one request at a time, politely (scraper user agent, robots.txt respected):
  1. robots.txt must allow /products.json;
  2. /products.json?limit=250 must return Shopify products;
  3. prints how many products and what kinds they are (taxonomy.subcategory_of).

Usage:  python scripts/check_store_feed.py https://store-one.pk https://store-two.com
Reads only public product data; nothing is stored.
"""

from __future__ import annotations

import asyncio
import collections
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.scraper.polite import PoliteClient  # noqa: E402
from shared.taxonomy import subcategory_of  # noqa: E402


async def check(fetcher: PoliteClient, base: str) -> None:
    url = base.rstrip("/") + "/products.json?limit=250"
    try:
        if not await fetcher.allowed(url):
            print(f"{base}: robots.txt does NOT allow the product feed - skip")
            return
        res = await fetcher.get(url)
    except Exception as e:  # noqa: BLE001 - a report, not a crash
        print(f"{base}: no answer ({type(e).__name__})")
        return
    if res.status_code != 200:
        print(f"{base}: HTTP {res.status_code}")
        return
    try:
        products = res.json().get("products", [])
    except ValueError:
        print(f"{base}: not a Shopify feed")
        return
    kinds = collections.Counter(
        subcategory_of(p.get("title", ""), p.get("product_type"), p.get("tags") if isinstance(p.get("tags"), list)
                       else str(p.get("tags", "")).split(","))
        for p in products
    )
    top = ", ".join(f"{k or 'other'} {n}" for k, n in kinds.most_common(8))
    print(f"{base}: OK, {len(products)} products on page 1 - {top}")


async def main(bases: list[str]) -> None:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        fetcher = PoliteClient(client)
        for base in bases:
            await check(fetcher, base)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
