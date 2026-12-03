"""Fixture bersama untuk semua test."""

import pytest

from tests.fakes import FakeSource


@pytest.fixture
def fake_source() -> FakeSource:
    """Sediakan FakeSource baru untuk setiap test."""
    return FakeSource()
