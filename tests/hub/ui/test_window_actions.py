"""HubMainWindow action path: row menu, inline, double-click, footer, UI_ACTIONS."""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core import actions as core_actions
from mcp_coder.hub.core.actions.base import Action, ActionContext, ActionScope
from mcp_coder.hub.core.assess.interactive_session import (
    SESSION_CELL,
    OpenMode,
    SessionCell,
)
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.model import (
    CellMap,
    GroupNode,
    HubSnapshot,
    IssueKey,
    RepoName,
    RowView,
)
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.ui.base import HubEngineLike, RunAction
from tests.hub.builders import DEFAULT_REPO, make_row, make_snapshot
from tests.hub.conftest import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

ORDERED_COLUMNS = sorted(COLUMNS, key=lambda c: c.order)
COL = {c.id: i for i, c in enumerate(ORDERED_COLUMNS)}


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _always(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return True


def _never(row: RowView | None, repo: RepoName | None, snap: HubSnapshot) -> bool:
    del row, repo, snap
    return False


def _action(  # pylint: disable=too-many-arguments
    action_id: str,
    order: int = 10,
    *,
    scope: ActionScope = "row",
    applies: Any = _always,
    inline: bool = False,
    confirm: Callable[[RowView | None], str | None] | None = None,
) -> Action:
    return Action(
        action_id,
        action_id.capitalize(),
        order,
        scope,
        applies=applies,
        run=_noop,
        inline=inline,
        confirm=confirm,
    )


def _ask(row: RowView | None) -> str | None:
    assert row is not None
    return f"Really for #{row.key[1]}?"


def _row(number: int = 1, **overrides: Any) -> RowView:
    return make_row(
        key=(DEFAULT_REPO, number),
        title=f"Issue {number}",
        url=f"https://github.com/{DEFAULT_REPO}/issues/{number}",
        **overrides,
    )


def _inline_snapshot(action_id: str) -> HubSnapshot:
    """Return a snapshot whose row shows ``action_id`` as its inline button."""
    return make_snapshot(rows=[_row(1, inline_action=action_id)])


KEY = (DEFAULT_REPO, 1)


def _window(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    registered: Sequence[Action],
    *,
    results: dict[str, ActionResult] | None = None,
    snapshot: HubSnapshot | None = None,
    columns: Sequence[Any] | None = None,
) -> Any:
    """Build a window over ``registered`` actions with one snapshot applied."""
    from PySide6.QtCore import QModelIndex

    monkeypatch.setattr(core_actions, "ACTIONS", list(registered))
    snap = snapshot if snapshot is not None else make_snapshot(rows=[_row(1)])
    engine = FakeEngine(
        [snap],
        FakeActionRunner(results),
        settings_path=tmp_path / "hub.json",
        columns=columns,
    )
    window = make_hub_window(engine)
    engine.emit_next()
    qtbot.waitUntil(
        lambda: window.model.rowCount(QModelIndex()) == len(snap.groups),
        timeout=2000,
    )
    return window


def _patch_question(monkeypatch: pytest.MonkeyPatch, answer: str) -> list[str]:
    from PySide6.QtWidgets import QMessageBox

    asked: list[str] = []
    button = getattr(QMessageBox.StandardButton, answer)

    def question(_parent: Any, _title: str, text: str, *_args: Any) -> Any:
        asked.append(text)
        return button

    monkeypatch.setattr(QMessageBox, "question", staticmethod(question))
    return asked


# -------------------------------------------------------------- row menu


def test_row_menu_lists_applying_row_actions_in_registry_order(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    registered = [
        _action("second", 20),
        _action("skipped", 5, applies=_never),
        _action("global", 1, scope="global"),
        _action("first", 10),
    ]
    window = _window(qtbot, make_hub_window, monkeypatch, tmp_path, registered)
    menu = window.row_menu(window.model.index(0, 0))
    assert menu is not None
    assert [entry.text() for entry in menu.actions()] == ["Second", "First"]


def test_row_menu_none_for_label_only_group(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    member = _row(2)
    header = GroupNode(
        key=(DEFAULT_REPO, 9), label="Epic", row=None, children=[member], summary=None
    )
    snapshot = make_snapshot(rows=[member], groups=(header,))
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go")],
        snapshot=snapshot,
    )
    assert window.row_menu(window.model.index(0, 0)) is None
    child = window.model.index(0, 0, window.model.index(0, 0))
    assert window.row_menu(child) is not None


def test_menu_entry_sends_action_with_row_key(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(qtbot, make_hub_window, monkeypatch, tmp_path, [_action("go")])
    menu = window.row_menu(window.model.index(0, 0))
    menu.actions()[0].trigger()
    assert window.engine.runner.calls == [("go", KEY, None)]


def test_row_menu_is_deleted_after_use(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    window = _window(qtbot, make_hub_window, monkeypatch, tmp_path, [_action("go")])
    window.show()
    qtbot.waitExposed(window)
    shown: list[str] = []
    destroyed: list[bool] = []

    def close_popup() -> None:
        menu = QApplication.activePopupWidget()
        try:
            shown.append(menu.actions()[0].text())
            menu.destroyed.connect(lambda *_: destroyed.append(True))
        finally:
            menu.close()

    pos = window.tree.visualRect(window.model.index(0, 0)).center()
    QTimer.singleShot(50, close_popup)
    window._on_row_menu_requested(pos)

    assert shown == ["Go"]
    qtbot.waitUntil(lambda: destroyed == [True], timeout=2000)


@pytest.mark.parametrize(("answer", "sent"), [("No", False), ("Yes", True)])
def test_menu_entry_with_confirm_runs_only_on_yes(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    answer: str,
    sent: bool,
) -> None:
    asked = _patch_question(monkeypatch, answer)
    window = _window(
        qtbot, make_hub_window, monkeypatch, tmp_path, [_action("go", confirm=_ask)]
    )
    window.row_menu(window.model.index(0, 0)).actions()[0].trigger()
    assert asked == ["Really for #1?"]
    assert window.engine.runner.calls == ([("go", KEY, None)] if sent else [])


# ---------------------------------------------------------------- inline


def test_inline_click_sends_the_action(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go", inline=True)],
        snapshot=_inline_snapshot("go"),
    )
    window._delegate.inline_clicked.emit("go", KEY)
    assert window.engine.runner.calls == [("go", KEY, None)]


@pytest.mark.parametrize(("answer", "sent"), [("No", False), ("Yes", True)])
def test_inline_click_with_confirm_runs_only_on_yes(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    answer: str,
    sent: bool,
) -> None:
    asked = _patch_question(monkeypatch, answer)
    registered = [_action("merge", inline=True, confirm=_ask)]
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        registered,
        snapshot=_inline_snapshot("merge"),
    )
    window._delegate.inline_clicked.emit("merge", KEY)
    assert asked == ["Really for #1?"]
    assert window.engine.runner.calls == ([("merge", KEY, None)] if sent else [])


def test_inline_click_with_unknown_id_or_key_sends_nothing(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go", inline=True)],
        snapshot=_inline_snapshot("go"),
    )
    window._delegate.inline_clicked.emit("missing", KEY)
    window._delegate.inline_clicked.emit("go", (DEFAULT_REPO, 404))
    assert not window.engine.runner.calls


# ---------------------------------------------------------- double-click


def _double_click_columns(ids: tuple[str, ...] = ("go",)) -> list[Any]:
    return [
        dataclasses.replace(spec, double_click=ids) if spec.id == "title" else spec
        for spec in COLUMNS
    ]


def test_double_click_sends_the_columns_applying_action(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go")],
        columns=_double_click_columns(),
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["repo"]))
    assert not window.engine.runner.calls
    window.tree.doubleClicked.emit(window.model.index(0, COL["title"]))
    assert window.engine.runner.calls == [("go", KEY, None)]


def test_double_click_with_non_applying_action_sends_nothing(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go", applies=_never)],
        columns=_double_click_columns(),
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["title"]))
    assert not window.engine.runner.calls


def test_double_click_runs_the_first_applicable_action_of_the_tuple(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Registry order puts "later" first: the tuple order decides, not the registry.
    registered = [_action("later", 10), _action("go", 20)]
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        registered,
        columns=_double_click_columns(("missing", "go", "later")),
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["title"]))
    assert window.engine.runner.calls == [("go", KEY, None)]


def test_tree_decoration_sits_in_the_title_column(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(qtbot, make_hub_window, monkeypatch, tmp_path, [_action("go")])
    assert window.tree.treePosition() == COL["title"]
    assert window.tree.indentation() == 11


def test_double_click_issue_and_status_run_open_and_refresh_issue(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot, make_hub_window, monkeypatch, tmp_path, core_actions.ACTIONS
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["issue"]))
    window.tree.doubleClicked.emit(window.model.index(0, COL["status"]))
    assert window.engine.runner.calls == [
        ("open_issue", KEY, None),
        ("refresh_issue", KEY, None),
    ]


def _session_row(
    *, text: str, open_mode: OpenMode | None, refusal: str | None
) -> RowView:
    cell = SessionCell(
        folder="C:/w/repo_1" if text else None,
        git="Clean" if text else None,
        active=False if text else None,
        to_be_deleted=False,
        session_count=1 if text else 0,
        kind="create" if open_mode == "launch" else None,
        no_launch=False,
        capacity=None,
        open_mode=open_mode,
        can_delete=bool(text),
        text=text,
        refusal=refusal,
    )
    return make_row(cells=CellMap({SESSION_CELL.name: cell}))


def test_double_click_on_refused_session_cell_shows_the_refusal(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    row = _session_row(text="closed", open_mode=None, refusal="issue closed")
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        core_actions.ACTIONS,
        snapshot=make_snapshot(rows=[row]),
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["session"]))
    assert window.footer.message.text() == "issue closed"
    assert window.footer.message.isVisibleTo(window.footer)
    assert not window.engine.runner.calls


@pytest.mark.parametrize("open_mode", ["launch", "intervention"])
def test_double_click_on_empty_session_cell_does_nothing(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    open_mode: OpenMode,
) -> None:
    row = _session_row(text="", open_mode=open_mode, refusal=None)
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        core_actions.ACTIONS,
        snapshot=make_snapshot(rows=[row]),
    )
    window.tree.doubleClicked.emit(window.model.index(0, COL["session"]))
    assert window.footer.message.text() == ""
    assert not window.engine.runner.calls


# ------------------------------------------------------ result handling


def test_failed_result_shows_message_in_footer(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go")],
        results={"go": ActionResult(ok=False, message="boom")},
    )
    window.run_action("go", KEY)
    qtbot.waitUntil(lambda: window.footer.message.text() == "boom", timeout=2000)
    assert window.footer.message.isVisibleTo(window.footer)


Call = tuple[ActionResult, IssueKey | None, RepoName | None, HubEngineLike, RunAction]


def _recording_handler(
    calls: list[Call], threads: list[threading.Thread], seen: list[Any]
) -> Callable[..., None]:
    def handler(
        result: ActionResult,
        key: IssueKey | None,
        repo: RepoName | None,
        engine: HubEngineLike,
        run_action: RunAction,
    ) -> None:
        threads.append(threading.current_thread())
        seen.append(engine.settings.get("missing", "default"))
        calls.append((result, key, repo, engine, run_action))

    return handler


def test_ui_action_handler_gets_result_key_repo_engine_and_run_action(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from mcp_coder.hub.ui import extensions

    calls: list[Call] = []
    threads: list[threading.Thread] = []
    seen: list[Any] = []
    handler = _recording_handler(calls, threads, seen)
    monkeypatch.setattr(
        extensions, "UI_ACTIONS", {"go": handler, "all": handler, "x": handler}
    )
    results = {
        "go": ActionResult(ok=True, payload={"rows": 1}),
        "all": ActionResult(ok=True, payload="global"),
        "x": ActionResult(ok=True, payload="repo"),
        "follow": ActionResult(ok=True),
    }
    registered = [_action("go"), _action("all", scope="global")]
    window = _window(
        qtbot, make_hub_window, monkeypatch, tmp_path, registered, results=results
    )

    window.row_menu(window.model.index(0, 0)).actions()[0].trigger()
    window.run_action("all")
    window.run_action("x", None, RepoName("r"))
    qtbot.waitUntil(lambda: len(calls) == 3, timeout=2000)

    assert all(thread is threading.main_thread() for thread in threads)
    assert seen == ["default"] * 3
    go, glob, repo = calls[0], calls[1], calls[2]
    assert go[0] is results["go"] and go[0].payload == {"rows": 1}
    assert go[1] == KEY and go[2] is None
    assert glob[0] is results["all"] and glob[1] is None and glob[2] is None
    assert repo[0] is results["x"] and repo[1] is None and repo[2] == RepoName("r")
    assert all(call[3] is window.engine for call in calls)

    go[4]("follow", None, RepoName("r"))
    assert window.engine.runner.calls[-1] == ("follow", None, RepoName("r"))


def test_ui_action_handler_runs_for_failed_result(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from mcp_coder.hub.ui import extensions

    received: list[ActionResult] = []

    def handler(result: ActionResult, *_args: Any) -> None:
        received.append(result)

    monkeypatch.setattr(extensions, "UI_ACTIONS", {"go": handler})
    window = _window(
        qtbot,
        make_hub_window,
        monkeypatch,
        tmp_path,
        [_action("go")],
        results={"go": ActionResult(ok=False, message="nope", payload="out")},
    )
    window.run_action("go", KEY)
    qtbot.waitUntil(lambda: len(received) == 1, timeout=2000)
    assert received[0].ok is False
    assert received[0].payload == "out"
    assert window.footer.message.text() == "nope"
