"""Parsing of the stylist's hidden product-search trigger.

The model ends a reply with ``[SMARTFIT_SEARCH: {...json...}]`` when it has
enough information to search (see system_prompt.py). The trigger is removed
from the text shown to the user and returned separately so the app can run the
product search (SFR-022).
"""

from __future__ import annotations

import json
import re
from typing import Any

# Complete trigger — same pattern the Flutter app used.
TRIGGER = re.compile(r"\[SMARTFIT_SEARCH:\s*(\{.*?\})\]", re.S)

# The mascot's mood, hidden at the start of a reply (system_prompt.py).
MOODS = ("happy", "excited", "sassy", "confused", "sad", "thinking", "love", "surprised", "proud",
         "wink", "eyeroll", "shrug", "clap", "dance", "hairflip", "cool",
         "vogue", "snap", "strut", "kiss", "selfie", "spin", "facepalm",
         "thumbsup", "nod", "headshake", "bow", "point", "laugh", "yawn", "measure")
MOOD_TAG = re.compile(r"\[MOOD:\s*([A-Za-z]+)\s*\]\s*")
MOOD_FRAGMENT = re.compile(r"\[MOOD[^\]]*$")  # a tag cut off by the token limit

# Truncated / malformed trigger (e.g. the model hit its token limit). Complete
# triggers are removed first, so anything still starting with the marker is
# broken — strip from the marker to the end. (The old Dart pattern used `[^]]`,
# which in Dart means "any character", so it leaked most truncated triggers.)
CLEANUP = re.compile(r"\[SMARTFIT_SEARCH.*$", re.S)
# Any other tag cut off at the very end, even before its name is complete ("[SMARTFIT",
# "[MOOD: ha"): an unclosed bracket of capitals. Seen 20 Nov 2026: a reply ended "[SMARTFIT".
TAG_FRAGMENT = re.compile(r"\[[A-Z][A-Z_]+(?::[^\]]*)?\s*$")

# "Open this screen" button under an app-help answer (system_prompt.py, APP HELP).
# Only these screens: anything else the model writes is dropped, never followed.
SCREENS = ("home", "tryon", "hairstyle", "chat", "wardrobe", "profile", "edit_profile", "help", "privacy")
OPEN_TAG = re.compile(r"\[SMARTFIT_OPEN:\s*([A-Za-z_\- ]+?)\s*\]")
OPEN_FRAGMENT = re.compile(r"\[SMARTFIT_OPEN[^\]]*$")  # cut off by the token limit


def parse_mood(raw: str) -> tuple[str, str | None]:
    """Remove every mood tag; return (text, the first known mood or None)."""
    found = [m.group(1).lower() for m in MOOD_TAG.finditer(raw)]
    mood = next((m for m in found if m in MOODS), None)
    text = MOOD_FRAGMENT.sub("", MOOD_TAG.sub("", raw))
    return text, mood


def parse_open(raw: str) -> tuple[str, str | None]:
    """Remove every open-screen tag; return (text, the first allowed screen or None)."""
    found = [m.group(1).strip().lower().replace("-", "_").replace(" ", "_") for m in OPEN_TAG.finditer(raw)]
    screen = next((f for f in found if f in SCREENS), None)
    text = OPEN_FRAGMENT.sub("", OPEN_TAG.sub("", raw))
    return text.rstrip(), screen


def parse_reply(raw: str) -> tuple[str, dict[str, Any] | None, str | None]:
    """Split a model reply into (display_text, parsed_search, raw_search_json).
    Mood and open-screen tags are removed too; use parse_mood() / parse_open() to read them."""
    raw, _ = parse_mood(raw)
    raw, _ = parse_open(raw)
    match = TRIGGER.search(raw)
    search_raw = match.group(1) if match else None

    search: dict[str, Any] | None = None
    if search_raw is not None:
        try:
            parsed = json.loads(search_raw)
            search = parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            search = None

    display = TRIGGER.sub("", raw)
    display = CLEANUP.sub("", display).strip()
    display = TAG_FRAGMENT.sub("", display).strip()
    return display, search, search_raw


# An app-help question whose answer came back without its [SMARTFIT_OPEN] tag (Gemini leaves it out
# now and then: the E2E run of 22 Nov 2026 got the right steps but no "Open Virtual Try-On" button).
# Only a clear "where is / how do I / can't find" question that names one screen gets the button.
_HELP_ASK = re.compile(
    r"\b(where|how\s+(do|can|to)|can'?t\s+find|cannot\s+find|not\s+finding|kahan|kahaan|kaise|kesay|kaisay|"
    r"nahi\s+mil|nahin\s+mil|dhoond)\b", re.I)
_HELP_SCREENS = (
    ("tryon", re.compile(r"\btry[\s-]?on\b|\btryon\b", re.I)),
    ("hairstyle", re.compile(r"\bhair\s*style|\bhairstyles?\b|\bhaircut", re.I)),
    ("wardrobe", re.compile(r"\bwardrobe\b|\bsaved\s+(items|outfits|looks)\b", re.I)),
    ("privacy", re.compile(r"\bdelete\s+(my\s+)?account\b|\bdeactivate\b|\bprivacy\b", re.I)),
    ("edit_profile", re.compile(r"\b(edit|change|update)\s+(my\s+)?(profile|measurements|photo)\b", re.I)),
)


def infer_open(message: str) -> str | None:
    """The screen a plain app-help question is about, when the model's answer lacked its tag; None
    for anything else (a style or product request never gets a button)."""
    if not _HELP_ASK.search(message or ""):
        return None
    hits = [screen for screen, rx in _HELP_SCREENS if rx.search(message)]
    return hits[0] if len(hits) == 1 else None
