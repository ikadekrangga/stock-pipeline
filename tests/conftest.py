"""Fixture bersama untuk semua test."""

import pytest
from tenacity import wait_none

from tests.fakes import FakeCalendar, FakeSource


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    """Matikan jeda retry di semua test supaya test tetap cepat."""
    monkeypatch.setattr("stock_pipeline.extract.RETRY_WAIT", wait_none())


@pytest.fixture
def fake_source() -> FakeSource:
    """Sediakan FakeSource baru untuk setiap test."""
    return FakeSource()


@pytest.fixture
def fake_calendar() -> FakeCalendar:
    """Sediakan kalender palsu yang buka setiap hari."""
    return FakeCalendar()
