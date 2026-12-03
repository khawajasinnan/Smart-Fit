"""An app-help answer without its [SMARTFIT_OPEN] tag still gets its button (22 Nov 2026)."""

from services.chat_orchestrator.tools import infer_open


def test_plain_help_questions_name_their_screen():
    assert infer_open("I can't find the virtual try-on in the app") == "tryon"
    assert infer_open("virtual try-on kahan hai?") == "tryon"
    assert infer_open("how do I change my hairstyle?") == "hairstyle"
    assert infer_open("How do I delete my account") == "privacy"


def test_style_requests_and_vague_questions_get_no_button():
    assert infer_open("show me a lawn suit for a wedding") is None
    assert infer_open("I love the try-on, it looks great") is None  # not a help question
    assert infer_open("where is the try-on and the hairstyle?") is None  # two screens: no guess
