"""Splitting days across processes keeps every day once, in order."""

from datetime import date, timedelta

from robust_crew.parallel import CHUNK_DAYS, map_days


def echo(days):
    return list(days)


def test_days_kept_once_and_in_order():
    days = [date(2023, 7, 1) + timedelta(days=k) for k in range(2 * CHUNK_DAYS + 3)]
    out = [r for part in map_days(echo, days) for r in part]
    assert out == days
