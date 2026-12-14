"""Fixtures shared by the ``load_timeline`` tests."""

import pytest

from tests.services.issue_timeline._fakes import Fakes


@pytest.fixture(name="fakes")
def fixture_fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    return Fakes(monkeypatch)
