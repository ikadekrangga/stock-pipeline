"""Test untuk kalender BEI dari exchange_calendars."""

from datetime import date

import pytest

from stock_pipeline.trading_calendar import XIDXCalendar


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
