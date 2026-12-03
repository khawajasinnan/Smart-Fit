"""General product CSV import (24 Nov 2026): products from any store, checked row by row before they
reach the catalog. Template and column guide: services/scraper/templates/product_import_template.csv
and PRODUCT_IMPORT.md next to it. Used by the admin endpoint POST /catalog/import-products and by
scripts/import_products_csv.py.

Every row becomes a ScrapedProduct (source "manual_csv") or is reported with its row number and
reasons; nothing is guessed: no price, size, stock or link is ever made up. A store from the feed list
(shared/feed_brands.py) must link to its own site; a new store is given a key from its name and all
its rows must link to one site.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from pydantic import ValidationError

from shared.feed_brands import FEED_BRANDS
from shared.product_links import is_product_page
from shared.schemas.catalog import ScrapedProduct
from shared.taxonomy import subcategory_of

REQUIRED = ("product_name", "brand", "category", "gender", "price", "image_url", "product_url")
OPTIONAL = ("subcategory", "clothing_type", "garment_slot", "discounted_price", "sizes", "colors", "fabric",
            "occasion", "availability", "source")
MAX_ROWS = 5000
IMAGE_EXT = re.compile(r"\.(jpe?g|png|webp)$", re.I)
IMAGE_HOSTS = {"cdn.shopify.com"}  # serves images without a file extension in the path's end
_GENDER = {"men": "men", "man": "men", "male": "men", "boys": "men", "gents": "men", "mens": "men",
           "women": "women", "woman": "women", "female": "women", "ladies": "women", "girls": "women",
           "womens": "women", "unisex": "unisex", "both": "unisex"}
_SLOTS = {"upper": "upper", "top": "upper", "lower": "lower", "bottom": "lower", "dress": "dress",
          "full": "dress", "full outfit": "dress", "suit": "dress", "none": None, "unstitched": None}
# garment type -> try-on slot, when garment_slot is empty
_SLOT_OF = {
    "lower": {"jeans", "trouser", "chinos", "shorts", "skirt", "palazzo"},
    "dress": {"shalwar-kameez", "kurta-pajama", "sherwani", "two-piece-suit", "three-piece-suit", "lawn-suit",
              "ladies-two-piece", "ladies-three-piece", "ladies-formal", "bridal", "gharara", "sharara", "anarkali",
              "frock", "maxi-dress", "abaya", "western-dress", "jumpsuit", "saree", "coord-set", "trouser-suit"},
    None: {"unstitched", "dupatta", "shawl", "hijab", "khussa", "chappal", "sandal", "loafer", "sneaker", "perfume",
           "watch", "cap"},
}
_OUT = {"out of stock", "out_of_stock", "sold out", "unavailable", "no", "false", "0"}
_IN = {"in stock", "in_stock", "available", "yes", "true", "1", ""}


def _list(value: str | None) -> list[str]:
    return [v.strip() for v in re.split(r"[|,;]", value or "") if v.strip()]


def _number(value: str | None) -> float | None:
    text = re.sub(r"(?i)(pkr|rs\.?|,|\s)", "", value or "")
    try:
        n = float(text)
    except ValueError:
        return None
    return n if n > 0 else None


def retailer_key(brand: str) -> str:
    """The catalog key for a brand: the feed list's own key, else a slug of its name."""
    b = brand.strip().lower()
    for fb in FEED_BRANDS:
        if b in (fb.key, fb.name.lower()):
            return fb.key
    return re.sub(r"[^a-z0-9]+", "-", b).strip("-")[:40].strip("-")


_FEED_HOSTS = {fb.key: (urlparse(fb.base_url).hostname or "").removeprefix("www.") for fb in FEED_BRANDS}


@dataclass
class ImportReport:
    rows: int = 0
    products: list[ScrapedProduct] = field(default_factory=list)
    invalid: list[dict] = field(default_factory=list)  # {"row": n, "problems": [...]}
    duplicates: list[dict] = field(default_factory=list)  # {"row": n, "product_id": ..., "first_row": m}
    missing: dict[str, int] = field(default_factory=dict)  # optional column -> rows without it
    warnings: list[str] = field(default_factory=list)

    def summary(self, existing_ids: set[str] | None = None) -> dict:
        new = [p for p in self.products if existing_ids is None or p.product_id not in existing_ids]
        return {"rows": self.rows, "valid": len(self.products), "new": len(new),
                "updated": len(self.products) - len(new), "invalid": self.invalid,
                "duplicates": self.duplicates, "missing_optional": self.missing, "warnings": self.warnings}


def _row_product(row: dict, scraped_at: datetime, hosts: dict[str, str]) -> tuple[ScrapedProduct | None, list[str]]:
    problems: list[str] = []
    name = (row.get("product_name") or "").strip()
    brand = (row.get("brand") or "").strip()
    if not name:
        problems.append("product_name is empty")
    elif name.upper().startswith("EXAMPLE"):
        problems.append("this is the template's example row: delete it")
    retailer = retailer_key(brand) if brand else ""
    if not retailer:
        problems.append("brand is empty")

    url = (row.get("product_url") or "").strip()
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if parsed.scheme != "https" or not host or parsed.path in ("", "/"):
        problems.append("product_url must be the product's own https page (not the home page)")
    elif retailer in _FEED_HOSTS and host != _FEED_HOSTS[retailer]:
        problems.append(f"product_url must be on {_FEED_HOSTS[retailer]} for {brand}")
    elif retailer and hosts.setdefault(retailer, host) != host:
        problems.append(f"all of {brand}'s products must link to one site ({hosts[retailer]})")
    elif not is_product_page(url):
        problems.append("product_url must be one product's page (…/products/<name>, …/product/<name> or "
                        "<name>.html), not a collection, search or home page")

    image = (row.get("image_url") or "").strip()
    ip = urlparse(image)
    if ip.scheme != "https" or not ip.hostname:
        problems.append("image_url must be an https link")
    elif not IMAGE_EXT.search(ip.path) and (ip.hostname or "").lower() not in IMAGE_HOSTS:
        problems.append("image_url must end in .jpg, .jpeg, .png or .webp")

    price = _number(row.get("price"))
    if price is None:
        problems.append("price must be a number above 0 (PKR)")
    discounted = None
    if (row.get("discounted_price") or "").strip():
        discounted = _number(row.get("discounted_price"))
        if discounted is None:
            problems.append("discounted_price must be a number above 0 (PKR) or empty")
        elif price is not None and discounted > price:
            problems.append("discounted_price is higher than price")

    gender = _GENDER.get((row.get("gender") or "").strip().lower())
    if gender is None:
        problems.append("gender must be men, women or unisex")

    category = (row.get("category") or "").strip().lower()
    if not category:
        problems.append("category is empty")
    sub_text = (row.get("subcategory") or row.get("clothing_type") or "").strip()
    kind = subcategory_of(sub_text) if sub_text else None
    kind = kind or subcategory_of(name, category)
    slot_raw = (row.get("garment_slot") or "").strip().lower()
    if slot_raw and slot_raw not in _SLOTS:
        problems.append("garment_slot must be upper, lower, dress or none")
    sizes = _list(row.get("sizes"))
    availability = (row.get("availability") or "").strip().lower()
    if availability in _OUT:
        in_stock = []
    elif availability in _IN:
        in_stock = sizes
    else:  # the sizes in stock, named one by one ("S|M")
        named = {s.lower() for s in _list(availability)}
        in_stock = [s for s in sizes if s.lower() in named]
        if not in_stock:
            problems.append("availability must be 'in stock', 'out of stock' or the sizes in stock (e.g. S|M)")
    if problems:
        return None, problems

    if slot_raw:
        slot = _SLOTS[slot_raw]
    else:
        slot = next((s for s, kinds in _SLOT_OF.items() if kind in kinds), "upper")
    if "/products/" in parsed.path and parsed.path.split("/products/", 1)[1].strip("/"):
        handle = parsed.path.split("/products/", 1)[1].strip("/").split("/")[0]
    else:
        handle = hashlib.sha1(f"{host}{parsed.path}".encode()).hexdigest()[:16]
    label = (kind or category).replace("-", " ")
    try:
        product = ScrapedProduct(
            product_id=f"{retailer}:{handle}", retailer=retailer, name=name,
            product_url=f"https://{parsed.hostname}{parsed.path}", image_url=image, image_urls=[image],
            price=discounted or price, sizes=in_stock, all_sizes=sizes, category=label, tryon_category=slot,
            gender=gender, colors=[c.lower() for c in _list(row.get("colors"))], source="manual_csv",
            scraped_at=scraped_at)
    except ValidationError as exc:
        return None, ["invalid " + ", ".join(str(e["loc"][0]) for e in exc.errors())]
    return product, []


def parse_product_csv(text: str) -> ImportReport:
    """Every row checked; the valid ones as products, the rest reported with reasons."""
    report = ImportReport()
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    columns = {(c or "").strip().lower() for c in reader.fieldnames or []}
    missing = [c for c in REQUIRED if c not in columns]
    if missing:
        report.invalid.append({"row": 1, "problems": [f"missing columns: {', '.join(missing)}"]})
        return report
    unknown = sorted(columns - set(REQUIRED) - set(OPTIONAL))
    if unknown:
        report.warnings.append(f"ignored columns: {', '.join(unknown)}")
    if not {"fabric", "occasion"}.isdisjoint(columns):
        report.warnings.append("fabric and occasion are checked but not stored yet (the catalog has no column "
                               "for them)")
    scraped_at = datetime.now(UTC)
    hosts: dict[str, str] = {}
    seen: dict[str, int] = {}
    for n, raw in enumerate(reader, start=2):  # row 1 is the header
        if n - 1 > MAX_ROWS:
            report.warnings.append(f"only the first {MAX_ROWS} rows were read")
            break
        row = {(k or "").strip().lower(): (v or "") for k, v in raw.items() if k}
        if not any(v.strip() for v in row.values()):
            continue  # blank line
        report.rows += 1
        for col in OPTIONAL:
            if not (row.get(col) or "").strip():
                report.missing[col] = report.missing.get(col, 0) + 1
        product, problems = _row_product(row, scraped_at, hosts)
        if problems:
            report.invalid.append({"row": n, "problems": problems})
            continue
        assert product is not None
        key = product.product_id
        if key in seen:
            report.duplicates.append({"row": n, "product_id": key, "first_row": seen[key]})
            continue
        seen[key] = n
        report.products.append(product)
    return report
