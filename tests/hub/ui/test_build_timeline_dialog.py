"""Build timeline dialog: one non-modal dialog per build, loaded on demand."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.jenkins_operations.models import BuildInfo
from mcp_coder.services.issue_timeline.build_llm import NO_END_TIME
from mcp_coder.services.issue_timeline.build_phases import (
    NO_PHASES_NOTICE,
    BuildPhases,
    PhaseTimelineRow,
    build_phases_text,
)
from tests.hub.fakes import FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

JOB = "Windows-Agents/Executor"
BUILD = (JOB, 7)
AT = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)
NOW = AT + timedelta(hours=1)


def _build() -> BuildInfo:
    return BuildInfo(
        job_path=JOB,
        folder="Windows-Agents",
        job_name="Executor",
        number=7,
        status="success",
        timestamp=AT,
        duration_ms=600_000,
        url="https://jenkins/job/Executor/7/",
    )


def _llm_rows() -> tuple[PhaseTimelineRow, ...]:
    return (
        PhaseTimelineRow(
            "phase",
            "implement",
            AT,
            AT + timedelta(minutes=9),
            status="ok",
            self_time=timedelta(minutes=2),
        ),
        PhaseTimelineRow(
            "llm",
            "LLM implement_task workflow=implement",
            AT + timedelta(minutes=1),
            AT + timedelta(minutes=5),
            depth=1,
            status="finished",
        ),
        PhaseTimelineRow(
            "tool",
            "read_file",
            AT + timedelta(minutes=2),
            AT + timedelta(minutes=2, seconds=3),
            depth=2,
        ),
        PhaseTimelineRow(
            "llm",
            "LLM review workflow=implement",
            AT + timedelta(minutes=6),
            AT + timedelta(minutes=9),
            depth=1,
            status=NO_END_TIME,
        ),
        PhaseTimelineRow("tool", "edit_file", None, None, depth=2),
    )


def _phases(
    rows: tuple[PhaseTimelineRow, ...] | None = None,
    notes: tuple[str, ...] = (),
    phases_error: str | None = None,
    llm_error: str | None = None,
    llm_store: str | None = None,
) -> BuildPhases:
    if rows is None:
        rows = (
            PhaseTimelineRow(
                "pipeline", "pipeline time", AT, AT + timedelta(minutes=1)
            ),
            PhaseTimelineRow(
                "phase",
                "implement",
                AT + timedelta(minutes=1),
                AT + timedelta(minutes=9),
                status="ok",
                self_time=timedelta(minutes=5),
            ),
            PhaseTimelineRow(
                "phase",
                "llm_call",
                AT + timedelta(minutes=2),
                AT + timedelta(minutes=5),
                depth=1,
                status="ok",
                step="3",
                self_time=timedelta(minutes=3),
            ),
        )
    source = None if phases_error else "1 mcp_coder log file(s)"
    return BuildPhases(
        _build(),
        NOW,
        rows,
        source,
        timedelta(0),
        notes,
        phases_error,
        llm_error,
        llm_store,
    )


@pytest.fixture(autouse=True, name="_clear_build_dialogs")
def fixture_clear_build_dialogs() -> Iterator[None]:
    """Start and end every test with no open build timeline dialog."""
    from mcp_coder.hub.ui import build_timeline_dialog

    for dialog in list(build_timeline_dialog.BUILD_DIALOGS.values()):
        dialog.close()
    build_timeline_dialog.BUILD_DIALOGS.clear()
    yield
    for dialog in list(build_timeline_dialog.BUILD_DIALOGS.values()):
        dialog.close()
    build_timeline_dialog.BUILD_DIALOGS.clear()


def _engine(tmp_path: Path, outcome: BuildPhases | BaseException | None) -> FakeEngine:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    engine.build_phases_result = outcome
    return engine


def _open(engine: FakeEngine) -> Any:
    from mcp_coder.hub.ui.build_timeline_dialog import open_build_timeline_dialog

    return open_build_timeline_dialog(BUILD, engine, None)


def test_rows_become_tree_items(qtbot: Any, tmp_path: Path) -> None:
    engine = _engine(tmp_path, _phases())
    dialog = _open(engine)

    qtbot.waitUntil(lambda: dialog.tree.topLevelItemCount() == 3, timeout=2000)
    assert "source: 1 mcp_coder log file(s)" in dialog.notes.text()
    assert dialog.tree.topLevelItem(2).text(3) == "  llm_call step=3"
    assert dialog.tree.topLevelItem(1).text(4) == "ok"
    assert engine.build_phases_calls == [BUILD]
    assert not dialog.isModal()
    assert dialog.windowTitle() == f"Build timeline — {JOB} #7"


def test_llm_rows_follow_the_phase_rows(qtbot: Any, tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path, _phases(_llm_rows(), llm_store="C:/ml.db")))

    qtbot.waitUntil(lambda: dialog.tree.topLevelItemCount() == 5, timeout=2000)
    what = [dialog.tree.topLevelItem(i).text(3) for i in range(5)]
    assert what == [
        "implement",
        "  LLM implement_task workflow=implement",
        "    read_file",
        "  LLM review workflow=implement",
        "    edit_file",
    ]
    assert dialog.tree.topLevelItem(1).text(4) == "finished"
    assert dialog.tree.topLevelItem(3).text(4) == NO_END_TIME
    assert dialog.tree.topLevelItem(4).text(0) == ""
    assert "LLM steps: 2 from C:/ml.db" in dialog.notes.text()


def test_llm_steps_nested_in_phases_are_indented(qtbot: Any, tmp_path: Path) -> None:
    rows = (
        PhaseTimelineRow(
            "phase", "implement", AT, AT + timedelta(minutes=9), status="ok"
        ),
        PhaseTimelineRow(
            "phase",
            "llm_call",
            AT + timedelta(minutes=1),
            AT + timedelta(minutes=5),
            depth=1,
            status="ok",
        ),
        PhaseTimelineRow(
            "llm",
            "LLM implement_task workflow=implement",
            AT + timedelta(minutes=2),
            AT + timedelta(minutes=4),
            depth=2,
            status="finished",
        ),
        PhaseTimelineRow(
            "tool",
            "read_file",
            AT + timedelta(minutes=3),
            AT + timedelta(minutes=3, seconds=1),
            depth=3,
        ),
    )
    dialog = _open(_engine(tmp_path, _phases(rows, llm_store="C:/ml.db")))

    qtbot.waitUntil(lambda: dialog.tree.topLevelItemCount() == 4, timeout=2000)
    assert (
        dialog.tree.topLevelItem(2).text(3)
        == "    LLM implement_task workflow=implement"
    )
    assert dialog.tree.topLevelItem(3).text(3) == "      read_file"


def test_greyed_llm_part_shows_the_reason(qtbot: Any, tmp_path: Path) -> None:
    from PySide6.QtWidgets import QApplication, QPushButton

    reason = "no MLflow runs for this build in C:/ml.db"
    phases = _phases(llm_error=reason, llm_store="C:/ml.db")
    dialog = _open(_engine(tmp_path, phases))

    qtbot.waitUntil(lambda: f"LLM steps: {reason}" in dialog.notes.text(), timeout=2000)
    assert dialog.tree.topLevelItemCount() == 3
    button = next(
        b for b in dialog.findChildren(QPushButton) if b.text() == "Copy as text"
    )
    button.click()
    assert f"LLM steps: {reason}" in QApplication.clipboard().text().splitlines()


def test_no_phase_lines_show_the_notice(qtbot: Any, tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path, _phases(rows=(), notes=(NO_PHASES_NOTICE,))))

    qtbot.waitUntil(lambda: NO_PHASES_NOTICE in dialog.notes.text(), timeout=2000)
    assert dialog.tree.topLevelItemCount() == 0


def test_phases_error_shows_the_reason(qtbot: Any, tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path, _phases(rows=(), phases_error="Jenkins: boom")))

    qtbot.waitUntil(lambda: "Jenkins: boom" in dialog.notes.text(), timeout=2000)


def test_failed_load_shows_the_exception(qtbot: Any, tmp_path: Path) -> None:
    dialog = _open(_engine(tmp_path, RuntimeError("no build")))

    qtbot.waitUntil(lambda: dialog.notes.text() == "no build", timeout=2000)
    assert dialog.tree.topLevelItemCount() == 0


def test_pending_load_reads_loading(qtbot: Any, tmp_path: Path) -> None:
    del qtbot
    dialog = _open(_engine(tmp_path, None))

    assert dialog.notes.text() == "loading…"
    assert dialog.tree.topLevelItemCount() == 0


def test_opening_again_reuses_the_dialog_and_reloads(
    qtbot: Any, tmp_path: Path
) -> None:
    from mcp_coder.hub.ui.build_timeline_dialog import BUILD_DIALOGS

    engine = _engine(tmp_path, _phases())
    first = _open(engine)
    qtbot.waitUntil(lambda: first.tree.topLevelItemCount() == 3, timeout=2000)

    engine.build_phases_result = _phases(rows=(), phases_error="Jenkins: later")
    second = _open(engine)

    assert second is first
    assert len(BUILD_DIALOGS) == 1
    assert engine.build_phases_calls == [BUILD, BUILD]
    qtbot.waitUntil(lambda: "Jenkins: later" in first.notes.text(), timeout=2000)
    assert first.tree.topLevelItemCount() == 0


def test_copy_as_text_puts_the_text_on_the_clipboard(
    qtbot: Any, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QApplication, QPushButton

    phases = _phases()
    dialog = _open(_engine(tmp_path, phases))
    qtbot.waitUntil(lambda: dialog.tree.topLevelItemCount() == 3, timeout=2000)
    button = next(
        b for b in dialog.findChildren(QPushButton) if b.text() == "Copy as text"
    )

    button.click()

    assert QApplication.clipboard().text() == build_phases_text(phases)


def test_closed_dialog_is_forgotten(qtbot: Any, tmp_path: Path) -> None:
    from mcp_coder.hub.ui.build_timeline_dialog import BUILD_DIALOGS

    _open(_engine(tmp_path, _phases())).close()

    qtbot.waitUntil(lambda: BUILD not in BUILD_DIALOGS, timeout=2000)


def test_zoom_change_fits_the_columns_to_the_new_font(
    qtbot: Any, tmp_path: Path
) -> None:
    from PySide6.QtWidgets import QWidget

    from mcp_coder.hub.ui.build_timeline_dialog import BuildTimelineDialog
    from mcp_coder.hub.ui.zoom import ZoomController

    parent = QWidget()
    qtbot.addWidget(parent)
    zoom = ZoomController(parent)
    dialog = BuildTimelineDialog(BUILD, _engine(tmp_path, None), parent)
    qtbot.addWidget(dialog)
    dialog.set_phases(_phases())
    tree = dialog.tree
    columns = range(tree.columnCount())
    before = [tree.columnWidth(c) for c in columns]

    zoom.announce(2.0)

    after = [tree.columnWidth(c) for c in columns]
    fitted = [
        max(tree.sizeHintForColumn(c), tree.header().sectionSizeHint(c))
        for c in columns
    ]
    assert after == fitted
    assert all(new > old for new, old in zip(after, before, strict=True))
