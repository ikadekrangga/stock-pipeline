"""Kalender perdagangan Bursa Efek Indonesia."""

from datetime import date, timedelta
from typing import Protocol

import exchange_calendars as xcals

IDX_CALENDAR_CODE = "XIDX"


class TradingCalendar(Protocol):
    """Kontrak untuk kalender hari perdagangan."""

    def is_trading_day(self, day: date) -> bool:
        """Kembalikan True kalau bursa buka pada tanggal itu."""
        ...


class XIDXCalendar:
    """Kalender BEI dari library exchange_calendars."""

    def __init__(self) -> None:
        self._calendar = xcals.get_calendar(IDX_CALENDAR_CODE)

    def is_trading_day(self, day: date) -> bool:
        """Kembalikan True kalau tanggal itu hari perdagangan BEI."""
        return bool(self._calendar.is_session(day.isoformat()))


def trading_days_between(
    calendar: TradingCalendar, start: date, end: date
) -> list[date]:
    """Daftar hari bursa dari start sampai end (keduanya inklusif)."""
    days = []
    day = start
    while day <= end:
        if calendar.is_trading_day(day):
            days.append(day)
        day += timedelta(days=1)
    return days
