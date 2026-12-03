"""Test untuk kalender BEI dari exchange_calendars."""

from datetime import date

import pytest

from stock_pipeline.trading_calendar import XIDXCalendar, trading_days_between
from tests.fakes import FakeCalendar


@pytest.fixture(scope="module")
def xidx() -> XIDXCalendar:
    """Buat kalender XIDX sekali untuk semua test di modul ini."""
    return XIDXCalendar()


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 2), True),
        (date(2026, 11, 28), False),
        (date(2026, 11, 29), False),
        (date(2026, 12, 25), False),
    ],
)
def test_xidx_trading_days(xidx, day, expected):
    assert xidx.is_trading_day(day) is expected


def test_trading_days_between_skips_closed_days_inclusive():
    calendar = FakeCalendar(closed_days={date(2026, 11, 28), date(2026, 11, 29)})

    days = trading_days_between(calendar, date(2026, 11, 27), date(2026, 11, 30))

    assert days == [date(2026, 11, 27), date(2026, 11, 30)]


def test_trading_days_between_single_day():
    days = trading_days_between(FakeCalendar(), date(2026, 12, 2), date(2026, 12, 2))

    assert days == [date(2026, 12, 2)]
