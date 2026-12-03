"""Phase 3 (24 Nov 2026): products from any store by CSV, every row checked before it reaches the
catalog; nothing made up."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.scraper import catalog_admin
from services.scraper.main import app
from services.scraper.product_import import parse_product_csv, retailer_key
from shared.config import settings
from shared.product_links import is_product_page

TEMPLATE = Path(__file__).resolve().parents[1] / "services/scraper/templates/product_import_template.csv"
HEADER = TEMPLATE.read_text(encoding="utf-8").splitlines()[0]


def row(**over):
    base = {"product_name": "Alor Crop Top", "brand": "Lulusar", "category": "tops", "subcategory": "",
            "gender": "women", "clothing_type": "western", "garment_slot": "", "price": "Rs 3,490",
            "discounted_price": "2990", "sizes": "XS|S|M", "colors": "Black", "fabric": "cotton",
            "occasion": "casual", "image_url": "https://cdn.shopify.com/s/files/1/a.jpg",
            "product_url": "https://lulusar.com/products/alor-crop-top", "availability": "in stock",
            "source": "lulusar.com"}
    base.update(over)
    return ",".join(f'"{base[c]}"' for c in HEADER.split(","))


def parse(*rows):
    return parse_product_csv("\n".join([HEADER, *rows]) + "\n")


def test_a_good_row_becomes_a_product_with_its_garment_type_and_slot():
    report = parse(row())
    assert not report.invalid and len(report.products) == 1
    p = report.products[0]
    assert p.product_id == "lulusar:alor-crop-top" and p.retailer == "lulusar"
    assert p.price == 2990  # the discounted price is the one shown
    assert p.category == "crop top" and p.tryon_category == "upper" and p.gender == "women"
    assert p.sizes == ["XS", "S", "M"] and p.colors == ["black"] and p.source == "manual_csv"
    assert any("fabric and occasion" in w for w in report.warnings)


@pytest.mark.parametrize(("over", "slot", "category"), [
    ({"product_name": "Peplum Gharara Set", "category": "ready-to-wear"}, "dress", "gharara"),
    ({"product_name": "Textured Skirt", "category": "women skirt"}, "lower", "skirt"),
    ({"product_name": "Plain Lawn Fabric", "category": "fabric", "subcategory": "unstitched"}, None, "unstitched"),
    ({"product_name": "Wide Pants", "category": "bottoms", "garment_slot": "lower"}, "lower", "trouser"),
    ({"product_name": "Ruby", "category": "bottoms", "garment_slot": "lower"}, "lower", "bottoms"),  # no type named
])
def test_try_on_slot_comes_from_the_garment_type(over, slot, category):
    p = parse(row(**over)).products[0]
    assert p.tryon_category == slot and p.category == category


@pytest.mark.parametrize(("over", "says"), [
    ({"product_name": "EXAMPLE - delete this row"}, "example row"),
    ({"price": "free"}, "price"),
    ({"price": "0"}, "price"),
    ({"discounted_price": "5000"}, "higher than price"),
    ({"gender": "kids"}, "gender"),
    ({"product_url": "https://evil.example/products/x"}, "lulusar.com"),  # a catalog store links to its own site
    ({"product_url": "https://lulusar.com/collections/tops"}, "one product's page"),
    ({"product_url": "http://lulusar.com/products/x"}, "https"),
    ({"image_url": "https://img.example/photo.gif"}, "image_url"),
    ({"garment_slot": "feet"}, "garment_slot"),
    ({"availability": "XL"}, "availability"),
])
def test_bad_rows_are_reported_with_their_reason_and_never_stored(over, says):
    report = parse(row(**over))
    assert not report.products
    assert report.invalid[0]["row"] == 2 and any(says in p for p in report.invalid[0]["problems"])


def test_new_stores_get_a_key_and_must_link_to_one_site():
    assert retailer_key("Lulusar") == "lulusar" and retailer_key("The Skin Fit!") == "the-skin-fit"
    report = parse(row(brand="The Skin Fit", product_url="https://theskinfit.com/products/a"),
                   row(brand="The Skin Fit", product_url="https://other.example/products/b"))
    assert len(report.products) == 1 and "one site" in report.invalid[0]["problems"][0]


def test_stock_duplicates_missing_columns_and_the_summary():
    report = parse(row(), row(sizes="S|M|L", availability="out of stock",
                              product_url="https://lulusar.com/products/b"),
                   row(availability="S|M", sizes="S|M|L", product_url="https://lulusar.com/products/c"),
                   row(colors="", fabric=""))  # the first row again
    assert [p.sizes for p in report.products] == [["XS", "S", "M"], [], ["S", "M"]]
    assert report.products[1].all_sizes == ["S", "M", "L"]
    assert report.duplicates == [{"row": 5, "product_id": "lulusar:alor-crop-top", "first_row": 2}]
    assert report.missing["colors"] == 1
    summary = report.summary({"lulusar:b"})
    assert summary["valid"] == 3 and summary["new"] == 2 and summary["updated"] == 1
    bad = parse_product_csv("product_name,brand\nX,Y\n")
    assert "missing columns" in bad.invalid[0]["problems"][0]


@pytest.mark.parametrize(("url", "ok"), [
    ("https://outfitters.com.pk/products/oversized-tee", True),
    ("https://store.example/product/linen-shirt/", True),
    ("https://store.example/p/12345", True),
    ("https://store.example/women/linen-shirt.html", True),
    ("https://store.example/collections/women.html", False),
    ("https://store.example/category/tops", False),
    ("https://store.example/", False),
])
def test_product_pages_of_other_stores_count_too(url, ok):
    assert is_product_page(url) is ok


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "catalog_store", "snapshot")
    monkeypatch.setattr(settings, "catalog_snapshot_path", str(tmp_path / "catalog.jsonl"))

    async def fake_resync():
        return None

    monkeypatch.setattr(catalog_admin, "_resync", fake_resync)
    with TestClient(app) as c:
        yield c


def test_the_admin_import_checks_first_then_stores_and_updates(client):
    text = "\n".join([HEADER, row(), row(price="abc", product_url="https://lulusar.com/products/z")]) + "\n"
    dry = client.post("/catalog/import-products", json={"csv_text": text, "dry_run": True}).json()
    assert dry["valid"] == 1 and dry["stored_in"] is None and len(dry["invalid"]) == 1
    assert client.get("/catalog/products").json()["total"] == 0  # nothing stored on a dry run
    done = client.post("/catalog/import-products", json={"csv_text": text}).json()
    assert done["new"] == 1 and done["stored_in"] == "snapshot"
    again = client.post("/catalog/import-products", json={"csv_text": text}).json()
    assert again["new"] == 0 and again["updated"] == 1
    assert client.get("/catalog/products").json()["total"] == 1
