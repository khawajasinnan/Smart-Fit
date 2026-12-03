"""What counts as one product's own page (SFR-037: "View on store" opens the exact product, never a
home, collection or search page). Shared by the recommendation service and the CSV import."""

from __future__ import annotations

from urllib.parse import urlparse

_PRODUCT_SEGMENTS = {"products", "product", "p", "item", "items", "dp"}
_LISTING_SEGMENTS = {"collections", "collection", "search", "pages", "category", "categories", "shop", "catalog"}


def is_product_page(url: str) -> bool:
    """True for an exact product page: Shopify's https://<shop>/products/<handle>, and (24 Nov 2026,
    stores imported by CSV) /product/<slug>, /p/<id>, /item/<id> or a <slug>.html page; false for
    home, collection or search pages."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.netloc:
        return False
    parts = [p for p in parsed.path.split("/") if p]
    if any(p in _PRODUCT_SEGMENTS for p in parts[:-1]):
        return True
    return bool(parts) and parts[-1].endswith(".html") and not _LISTING_SEGMENTS & set(parts)
