"""Import products from a CSV file into the catalog (24 Nov 2026).

    .venv-cpu\\Scripts\\python scripts\\import_products_csv.py products.csv --dry-run   # check only
    .venv-cpu\\Scripts\\python scripts\\import_products_csv.py products.csv             # check + store

The columns and rules are in services/scraper/templates/PRODUCT_IMPORT.md. Stores into the active
catalog (Supabase `products` with SUPABASE_SERVICE_KEY in the root .env, else the local snapshot). Run
the backend afterwards (or its catalog refresh) so recommendations pick the new products up.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

from services.scraper.product_import import parse_product_csv  # noqa: E402
from shared import catalog_store  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("csv")
    ap.add_argument("--dry-run", action="store_true", help="check every row, store nothing")
    a = ap.parse_args()
    report = parse_product_csv(Path(a.csv).read_text(encoding="utf-8-sig"))
    async with httpx.AsyncClient(timeout=120) as client:
        existing = {p.product_id for p in await catalog_store.load_products(client)}
        summary = report.summary(existing)
        if report.products and not a.dry_run:
            summary["stored_in"] = await catalog_store.save_products(client, report.products)
    print(json.dumps(summary, indent=1))
    print(f"\n{summary['valid']} of {summary['rows']} rows valid ({summary['new']} new, {summary['updated']} updated), "
          f"{len(summary['invalid'])} invalid, {len(summary['duplicates'])} duplicates"
          + (" - nothing stored (dry run)" if a.dry_run else ""))
    return 1 if summary["invalid"] and not summary["valid"] else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
