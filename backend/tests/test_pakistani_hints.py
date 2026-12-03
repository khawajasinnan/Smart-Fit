"""Pakistani dressing know-how in the look-score hints and the culture guides (23 Nov 2026)."""

from datetime import date

from services.scoring.hints import event_tip, length_tip, season_tip
from shared.culture_styles import culture_guide, culture_key


def test_wedding_events_get_their_own_dress_code():
    assert "leave red to the bride" in event_tip("baraat", True)
    assert "sherwani" in event_tip("Baraat", False)
    assert "pastel" in event_tip("walima", True) and "suit" in event_tip("walima", False)
    assert "yellow" in event_tip("mehndi", True)
    assert event_tip("office", True) is None


def test_length_follows_height_and_build_for_eastern_wear():
    assert "below the knee" in length_tip({"height_cm": 152, "weight_kg": 48}, True, "Lawn 3 Piece")
    assert "sherwani" in length_tip({"height_cm": 186, "weight_kg": 80}, False, "Kurta Shalwar")
    assert "never tight across the belly" in length_tip({"height_cm": 170, "weight_kg": 95}, False, "kurta")
    assert "vertical lines" in length_tip({"height_cm": 170, "weight_kg": 95}, False, "Slim Fit Jeans")
    assert length_tip({"height_cm": 165, "weight_kg": 60}, True, "Lawn 3 Piece") is None  # nothing to correct
    assert length_tip({}, True, "Lawn 3 Piece") is None


def test_fabric_against_the_season():
    assert "cooler" in season_tip("Karandi Suit", date(2026, 6, 1))
    assert "shawl" in season_tip("Printed Lawn 2 Piece", date(2026, 12, 10))
    assert season_tip("Printed Lawn 2 Piece", date(2026, 6, 1)) is None
    assert season_tip("Khaddar Suit", date(2026, 3, 15)) is None  # spring: either is fine


def test_kashmiri_and_hazarewal_guides():
    assert culture_key("Azad Kashmir") == "kashmiri" and culture_key("Hindko") == "hazarewal"
    k = culture_guide("Kashmiri", "female")
    assert k["label"] == "Kashmiri" and any("pheran" in look["name"].lower() for look in k["outfits"])
    assert culture_guide("Hazara", "male")["label"] == "Hazarewal"
