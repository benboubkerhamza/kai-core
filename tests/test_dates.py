from datetime import UTC, datetime, timedelta

import pytest

from kai.core.dates import normalize_recent_past

NOW = datetime(2026, 12, 8, 15, 0, tzinfo=UTC)


def test_naive_date_gets_local_timezone() -> None:
    result = normalize_recent_past(datetime.now() - timedelta(hours=1))
    assert result.tzinfo is not None


def test_recent_date_with_timezone_is_kept() -> None:
    value = NOW - timedelta(days=2)
    assert normalize_recent_past(value, now=NOW) == value


def test_future_date_is_rejected() -> None:
    with pytest.raises(ValueError, match="futur"):
        normalize_recent_past(NOW + timedelta(hours=1), now=NOW)


def test_small_clock_skew_is_tolerated() -> None:
    value = NOW + timedelta(minutes=2)
    assert normalize_recent_past(value, now=NOW) == value


def test_date_older_than_30_days_is_rejected() -> None:
    with pytest.raises(ValueError, match="30 jours"):
        normalize_recent_past(NOW - timedelta(days=31), now=NOW)


def test_exactly_30_days_ago_is_accepted_even_seconds_later() -> None:
    """Bug A7 : le cerveau envoie « il y a 30 jours » arrondi à la minute ; la validation a
    lieu quelques secondes plus tard. La limite se compte en jours calendaires."""
    sent = (NOW - timedelta(days=30)).replace(second=0, microsecond=0)
    assert normalize_recent_past(sent, now=NOW + timedelta(seconds=40)) == sent


def test_31_calendar_days_ago_is_still_rejected() -> None:
    with pytest.raises(ValueError, match="30 jours"):
        normalize_recent_past(NOW - timedelta(days=31), now=NOW)
