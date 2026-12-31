"""Tests for environment configuration parsing."""

import pytest

from app.config import parse_admin_ids


def test_parse_admin_ids_deduplicates_and_ignores_empty_entries():
    assert parse_admin_ids("123, 456,123,, 789 ") == (123, 456, 789)


def test_parse_admin_ids_allows_empty_allowlist():
    assert parse_admin_ids("  ") == ()


@pytest.mark.parametrize("raw_value", ["abc", "123,x", "0", "-5"])
def test_parse_admin_ids_rejects_invalid_values(raw_value):
    with pytest.raises(ValueError):
        parse_admin_ids(raw_value)
