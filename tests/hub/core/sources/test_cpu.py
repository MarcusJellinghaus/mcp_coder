"""Tests for hub.core.sources.cpu: ``CpuSource.poll``."""

from __future__ import annotations

from datetime import timedelta

from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.sources.base import PollContext
from mcp_coder.hub.core.sources.cpu import CPU, CpuSource
from tests.hub.builders import NOW, make_registry, make_snapshot
from tests.hub.conftest import FakeClock


class Reader:
    """Scripted CPU reader that counts its calls."""

    def __init__(self, *values: float) -> None:
        self._values = list(values)
        self.calls = 0

    def __call__(self) -> float:
        value = self._values[self.calls]
        self.calls += 1
        return value


def _ctx() -> PollContext:
    return PollContext(
        repos=make_registry("repo"),
        settings=Settings({}),
        snapshot=make_snapshot(),
        active_keys=frozenset(),
        full=False,
    )


def test_source_attributes() -> None:
    source = CpuSource()
    assert source.name == "cpu"
    assert source.cost == "local"
    assert source.interval == timedelta(seconds=3)
    assert source.after == ()
    assert source.enabled(Settings({})) is True


def test_first_poll_gives_no_fact() -> None:
    source = CpuSource(read=Reader(0.0), clock=FakeClock())

    result = source.poll(_ctx())

    assert CPU not in result.global_facts
    assert not result.facts


def test_second_poll_gives_reading_at_clock_time() -> None:
    source = CpuSource(read=Reader(0.0, 42.5), clock=FakeClock())
    source.poll(_ctx())

    result = source.poll(_ctx())

    fact = result.global_facts[CPU]
    assert fact.value == 42.5
    assert fact.fetched_at == NOW
    assert not result.facts


def test_reader_is_called_once_per_poll() -> None:
    reader = Reader(0.0, 10.0, 20.0)
    source = CpuSource(read=reader, clock=FakeClock())

    for expected in (1, 2, 3):
        source.poll(_ctx())
        assert reader.calls == expected
