"""Fixture bersama untuk semua test."""

import pytest

from tests.fakes import FakeCalendar, FakeSource


@pytest.fixture
def fake_source() -> FakeSource:
    """Sediakan FakeSource baru untuk setiap test."""
    return FakeSource()


@pytest.fixture
def fake_calendar() -> FakeCalendar:
    """Sediakan kalender palsu yang buka setiap hari."""
    return FakeCalendar()
