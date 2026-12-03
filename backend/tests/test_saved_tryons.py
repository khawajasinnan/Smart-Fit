"""Saved try-ons (29 Nov 2026): a user keeps try-ons (store products or their own clothes) in their
account and finds them on the try-on screen; nobody can save, see or sign another user's images."""

import json

import pytest
from fastapi.testclient import TestClient

from services.tryon import main as tryon

USER = {"x-user-id": "user-a"}
OTHER = {"x-user-id": "user-b"}


@pytest.fixture
def client(monkeypatch):
    store: dict[str, bytes] = {}

    async def upload(_c, _bucket, path, data, _type):
        store[path] = data
        return path

    async def download(_c, _bucket, path):
        return store.get(path)

    async def signed(_c, _bucket, path, expires_in=None):
        return f"https://signed/{path}"

    monkeypatch.setattr(tryon, "storage_upload", upload)
    monkeypatch.setattr(tryon, "storage_download", download)
    monkeypatch.setattr(tryon, "storage_signed_url", signed)
    with TestClient(tryon.app) as c:
        c.store = store
        yield c


def test_save_list_and_remove(client):
    assert client.get("/tryon/saved", headers=USER).json() == {"items": []}
    body = {"title": "My blue kurta", "paths": {"front": "user-a/abc.jpg", "back": "user-a/def.jpg"}}
    res = client.post("/tryon/saved", json=body, headers=USER)
    assert res.status_code == 201
    saved = res.json()
    assert saved["title"] == "My blue kurta" and saved["product"] is None
    items = client.get("/tryon/saved", headers=USER).json()["items"]
    assert [i["id"] for i in items] == [saved["id"]]
    # saving the same images again updates the entry instead of adding a second one
    again = client.post("/tryon/saved", json={**body, "title": "Kurta (blue)"}, headers=USER).json()
    assert again["id"] == saved["id"]
    assert len(client.get("/tryon/saved", headers=USER).json()["items"]) == 1
    assert client.delete(f"/tryon/saved/{saved['id']}", headers=USER).status_code == 204
    assert client.get("/tryon/saved", headers=USER).json() == {"items": []}


def test_a_store_product_keeps_its_card_data(client):
    product = {"product_url": "https://store.pk/p/1", "title": "Lawn suit", "brand": "Brand"}
    res = client.post("/tryon/saved", json={"title": "Lawn suit", "paths": {"front": "user-a/x.jpg"},
                                            "product": product}, headers=USER)
    assert res.json()["product"] == product


def test_nobody_saves_or_sees_another_users_images(client):
    bad = client.post("/tryon/saved", json={"title": "x", "paths": {"front": "user-b/abc.jpg"}}, headers=USER)
    assert bad.status_code == 422
    sneaky = client.post("/tryon/saved", json={"title": "x", "paths": {"front": "user-a/../user-b/a.jpg"}},
                         headers=USER)
    assert sneaky.status_code == 422
    client.post("/tryon/saved", json={"title": "mine", "paths": {"front": "user-a/abc.jpg"}}, headers=USER)
    assert client.get("/tryon/saved", headers=OTHER).json() == {"items": []}
    assert client.get("/tryon/saved").status_code == 401  # no user
    # the list file itself is never signed out
    urls = client.post("/tryon/sign", json={"paths": ["user-a/saved/index.json"]}, headers=USER).json()["urls"]
    assert urls == {}


def test_only_known_angles_and_a_limit(client):
    assert client.post("/tryon/saved", json={"title": "x", "paths": {"top": "user-a/a.jpg"}},
                       headers=USER).status_code == 422
    client.store["user-a/saved/index.json"] = json.dumps([
        {"id": f"i{n}", "title": "t", "paths": {"front": f"user-a/{n}.jpg"}, "saved_at": "2026-11-29T00:00:00Z"}
        for n in range(tryon.MAX_SAVED_TRYONS)]).encode()
    full = client.post("/tryon/saved", json={"title": "one more", "paths": {"front": "user-a/new.jpg"}},
                       headers=USER)
    assert full.status_code == 422 and full.json()["error"]["code"] == "TOO_MANY"
