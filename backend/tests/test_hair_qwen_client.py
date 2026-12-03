"""Qwen-Image-Edit draws the hairstyles and the hair app lays only its new hair on the photo.
3 Dec 2026: every style of a request goes to ONE GPU in one call (edit_many: one cold start, fewer Modal
credits), and a style Qwen couldn't draw is left out: HairFast never draws in its place (its own drawings
changed the face and left the old hair)."""

from services.hairstyle import gpu_client
from services.hairstyle.catalog import load_catalog
from shared.config import settings


class _Call:
    def __init__(self, value):
        self.value = value

    def get(self, timeout=None):
        if isinstance(self.value, Exception):
            raise self.value
        return self.value


def _fakes(monkeypatch, qwen_result):
    calls, rendered = [], {}

    class Qwen:
        class edit_many:  # noqa: N801 - mirrors the Modal method
            @staticmethod
            def spawn(face, items):
                calls.append((face, [name for _, name, _, _ in items]))
                return _Call(qwen_result)

        class warm:  # noqa: N801
            @staticmethod
            def spawn():
                return None

    class Hair:
        class render:  # noqa: N801
            @staticmethod
            def spawn(face, ids, **kwargs):
                rendered.update(kwargs, ids=ids)
                return _Call({"ok": True, "original": b"o", "previews": {i: b"p" for i in ids}})

        class warm:  # noqa: N801
            @staticmethod
            def spawn():
                return None

    monkeypatch.setattr(settings, "hairstyle_backend", "modal")
    monkeypatch.setattr(settings, "hairstyle_engine", "modal")
    monkeypatch.setattr(settings, "hairstyle_qwen", True)
    monkeypatch.setattr(gpu_client, "_get", lambda: Hair)
    monkeypatch.setattr(gpu_client, "_qwen", lambda: Qwen)
    return calls, rendered


def test_all_styles_go_to_one_gpu_call_and_only_the_drawn_ones_are_laid_in(monkeypatch):
    styles = [e for e in load_catalog() if e.features.gender == "male"][:3]
    calls, rendered = _fakes(monkeypatch, [{"ok": True, "jpeg": b"q0"}, {"ok": False, "message": "oom"},
                                           {"ok": True, "jpeg": b"q2"}])
    out = gpu_client.render(b"photo", [e.id for e in styles], qwen_jpeg=b"closeup")
    assert out["ok"] and len(calls) == 1  # one call for every style
    assert calls[0][0] == b"closeup"  # Qwen draws on the head close-up
    assert rendered["generated"] == {styles[0].id: b"q0", styles[2].id: b"q2"}
    assert rendered["ids"] == [styles[0].id, styles[2].id]  # the one Qwen missed is left out


def test_nothing_drawn_by_qwen_means_no_preview_not_hairfast(monkeypatch):
    styles = [e for e in load_catalog() if e.features.gender == "female"][:2]
    _, rendered = _fakes(monkeypatch, TimeoutError())
    assert gpu_client.render(b"photo", [e.id for e in styles]) is None
    assert "ids" not in rendered  # the hair app was never asked to draw on its own


def test_with_qwen_switched_off_the_hair_app_draws_everything(monkeypatch):
    styles = [e for e in load_catalog() if e.features.gender == "female"][:2]
    _, rendered = _fakes(monkeypatch, [])
    monkeypatch.setattr(settings, "hairstyle_qwen", False)
    assert gpu_client.render(b"photo", [e.id for e in styles])["ok"]
    assert "generated" not in rendered


def test_a_style_without_bangs_says_so_to_qwen():
    """3 Dec 2026: for a high ponytail Qwen kept the woman's own fringe."""
    from services.hairstyle.catalog import load_extra_styles

    base = load_catalog()
    by_id = {e.id: e for e in [*base, *load_extra_styles(base)]}
    if "x-female-high-ponytail" in by_id:
        assert "no bangs" in gpu_client.style_words(by_id["x-female-high-ponytail"])
    if "x-female-curtain-bangs" in by_id:
        assert "no bangs" not in gpu_client.style_words(by_id["x-female-curtain-bangs"])
