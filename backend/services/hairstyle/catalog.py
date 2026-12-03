"""The hairstyle catalog: transparent hair cut-outs + their anchors and features.

Built once by scripts/build_hairstyle_catalog.py from CelebAMask-HQ (hand-
annotated hair masks on CelebA-HQ faces; non-commercial research licence,
so the cut-outs are not committed to git). Layout:

    services/hairstyle/catalog/index.json      list of entries (below)
    services/hairstyle/catalog/<id>.png        RGBA hair cut-out
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import cv2

from services.hairstyle.overlay import HairAsset
from services.hairstyle.shape_classifier import StyleFeatures
from services.hairstyle.style_names import DROPPED, STYLE_NAMES

logger = logging.getLogger("smartfit.hairstyle.catalog")

CATALOG_DIR = Path(__file__).resolve().parent / "catalog"
INDEX_NAME = "index.json"


@dataclass
class CatalogEntry:
    id: str
    name: str
    colour: str
    features: StyleFeatures
    asset: HairAsset
    source: str  # e.g. "CelebAMask-HQ #1234"
    traits: str = ""  # what makes the style, e.g. "chin length, rounded, soft bangs" (style_names.py)
    guide: str = ""  # an extra style (extra_styles.py): its mannequin picture; only the AI (Qwen) draws it


def celeba_number(source: str) -> str | None:
    m = re.search(r"#(\d+)", source or "")
    return m.group(1) if m else None


def entry_from_json(item: dict, directory: Path) -> CatalogEntry:
    rgba = cv2.imread(str(directory / item["file"]), cv2.IMREAD_UNCHANGED)
    if rgba is None or rgba.ndim != 3 or rgba.shape[2] != 4:
        raise ValueError(f"{item['file']} is not an RGBA PNG")
    f = item["features"]
    named = STYLE_NAMES.get(celeba_number(item.get("source", "")) or "")
    return CatalogEntry(
        id=item["id"],
        name=named[0] if named else item["name"],
        traits=named[1] if named else "",
        colour=item.get("colour", ""),
        features=StyleFeatures(gender=f["gender"], length=f["length"], bangs=bool(f["bangs"]), wavy=bool(f["wavy"]),
                               top_volume=float(f["top_volume"]), side_width=float(f["side_width"])),
        asset=HairAsset(rgba=rgba, anchors=item["anchors"], skin_luma=item.get("skin_luma")),
        source=item.get("source", ""),
    )


def load_extra_styles(base: list[CatalogEntry], directory: Path = CATALOG_DIR) -> list[CatalogEntry]:
    """The gallery's extra styles (extra_styles.py) whose mannequin picture is made (catalog/<id>.jpg,
    scripts/make_gallery_styles.py). Each borrows its source cut-out's features and anchors; `guide` marks
    it as drawn only by the AI."""
    from dataclasses import replace

    from services.hairstyle.extra_styles import EXTRA_STYLES

    by_id = {e.id: e for e in base}
    out = []
    for s in EXTRA_STYLES:
        src, pic = by_id.get(s["source"]), directory / f"{s['id']}.jpg"
        if src is None or not pic.exists():
            continue
        length = s["length"] if s["length"] in ("short", "medium", "long") else "long"
        out.append(CatalogEntry(
            id=s["id"], name=s["name"], traits=s["traits"], colour="", source=f"SmartFit mannequin ({s['source']})",
            features=replace(src.features, gender=s["gender"], length=length), asset=src.asset, guide=str(pic)))
    if out:
        logger.info("hairstyle gallery: %d extra styles", len(out))
    return out


def load_catalog(directory: Path = CATALOG_DIR) -> list[CatalogEntry]:
    """Every valid entry; a broken file is logged and skipped, never fatal."""
    index = directory / INDEX_NAME
    if not index.exists():
        return []
    entries = []
    for item in json.loads(index.read_text(encoding="utf-8")):
        if celeba_number(item.get("source", "")) in DROPPED:
            continue  # its hair can't be read (a hat, a hand, a blurred top ...): style_names.py
        try:
            entries.append(entry_from_json(item, directory))
        except (KeyError, ValueError, TypeError) as exc:
            logger.warning("skipping hairstyle %s: %s", item.get("id"), exc)
    logger.info("hairstyle catalog: %d styles", len(entries))
    return entries
