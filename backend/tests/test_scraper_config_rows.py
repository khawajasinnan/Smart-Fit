"""Every store the app crawls has a row in public.scraper_config (SFR-040), so the admin panel's Scraper
page can show, pause and refresh it. 1 Dec 2026: the 9 stores added on 29 Nov had none."""

import re
from pathlib import Path

from shared.feed_brands import BY_KEY, MANUAL_BRANDS

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def _seeded() -> set[str]:
    keys: set[str] = set()
    for sql in sorted(MIGRATIONS.glob("*.sql")):
        text = sql.read_text(encoding="utf-8")
        for block in re.findall(r"INSERT INTO public\.scraper_config[^;]*;", text, flags=re.S):
            keys |= set(re.findall(r"\(\s*'([a-z0-9-]+)'\s*,", block))
    return keys


def test_every_crawled_store_has_a_settings_row():
    missing = sorted((set(BY_KEY) | set(MANUAL_BRANDS)) - _seeded())
    assert not missing, f"add a supabase migration inserting scraper_config rows for: {missing}"
