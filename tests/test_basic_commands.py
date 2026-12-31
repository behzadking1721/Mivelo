"""Tests for Mivelo's currently available basic commands."""

from app.handlers.commands import build_profile_text


def test_profile_reports_adult_self_declaration_without_personal_metadata():
    text = build_profile_text(
        {
            "is_blocked": 0,
            "is_adult_confirmed": 1,
            "telegram_id": 123456,
            "created_at": "2027-01-01",
        }
    )

    assert "Registration: active" in text
    assert "18+ self-declaration confirmed" in text
    assert "Anonymous matching: available with /find" in text
    assert "123456" not in text
    assert "2027-01-01" not in text


def test_profile_shows_matching_unavailable_until_age_declaration():
    text = build_profile_text(
        {"is_blocked": 0, "is_adult_confirmed": 0}
    )

    assert "18+ self-declaration not completed" in text
    assert "matching: unavailable" in text
    assert "/start" in text
    assert "available with /find" not in text


def test_profile_handles_missing_user():
    assert "/start" in build_profile_text(None)


def test_profile_does_not_expose_blocked_account_details():
    text = build_profile_text({"is_blocked": 1, "is_adult_confirmed": 1})

    assert text == "Your Mivelo account is currently unavailable."
    assert "18+" not in text
