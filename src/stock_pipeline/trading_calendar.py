"""Kalender perdagangan BEI."""

from datetime import date
from typing import Protocol

import exchange_calendars as xcals

IDX_CALENDAR_CODE = "XIDX"


class TradingCalendar(Protocol):
    """Kontrak Kalendar perdagangan."""

    def is_trading_day(self, day: date) -> bool:
        """Return True apabila termasuk kalender perdagangan."""
        ...


class XIDXCalendar:
    """Kalender BEI dari library exchange_calendars"""

    def __init__(self) -> None:
        self._calendar = xcals.get_calendar(IDX_CALENDAR_CODE)

    def is_trading_day(self, day: date) -> bool:
        """Return True kalau hari itu hari perdagangan BEI."""
        return bool(self._calendar.is_session(day.isoformat()))
