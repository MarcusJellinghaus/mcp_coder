"""Star UI: row-action handlers and the View → Star an issue… dialog."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.hub.core.actions.favourites import AddFavouritePayload
from mcp_coder.hub.core.model import HubSnapshot, IssueKey, RepoName
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.rows.favourites import LOCAL_FAVOURITES
from tests.hub.builders import (
    DEFAULT_REPO,
    make_issue,
    make_repo_ref,
    make_row,
    make_snapshot,
)
from tests.hub.fakes import FakeActionRunner, FakeEngine

pytestmark = pytest.mark.hub_ui_integration

pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtWidgets")

# pylint: disable=wrong-import-position
from mcp_coder.hub.ui import extensions  # noqa: E402
from mcp_coder.hub.ui.favourite_dialog import (  # noqa: E402
    HIDDEN_MESSAGE,
    AddFavouriteDialog,
    open_add_favourite_dialog,
    set_favourite_handler,
)

KEY: IssueKey = (DEFAULT_REPO, 7)
REPO = RepoName("repo")

OTHER_REPO = "owner/other"
ROW_KEY: IssueKey = (DEFAULT_REPO, 1)
OTHER_ROW_KEY: IssueKey = (OTHER_REPO, 9)
OPEN_KEY: IssueKey = (DEFAULT_REPO, 2)
CLOSED_KEY: IssueKey = (DEFAULT_REPO, 3)
PAYLOAD = AddFavouritePayload(
    repos=(make_repo_ref("repo", 0), make_repo_ref("other", 1))
)


def _no_run(action_id: str, key: IssueKey | None, repo: RepoName | None) -> None:
    raise AssertionError(f"unexpected run_action({action_id!r}, {key!r}, {repo!r})")


@pytest.mark.parametrize("on", [True, False])
def test_ok_result_sets_the_local_favourite(tmp_path: Path, on: bool) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(ActionResult(ok=True), KEY, REPO, engine, _no_run, on=on)
    assert engine.local_favourites_set == [(KEY, on)]


def test_failed_result_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(
        ActionResult(ok=False, message="row is busy"),
        KEY,
        REPO,
        engine,
        _no_run,
        on=True,
    )
    assert not engine.local_favourites_set


def test_missing_key_does_nothing(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    set_favourite_handler(ActionResult(ok=True), None, REPO, engine, _no_run, on=True)
    assert not engine.local_favourites_set


@pytest.mark.parametrize(
    ("action_id", "on"), [("add_favourite", True), ("remove_favourite", False)]
)
def test_ui_actions_map_both_ids(tmp_path: Path, action_id: str, on: bool) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    handler = extensions.UI_ACTIONS[action_id]
    handler(ActionResult(ok=True), KEY, REPO, engine, _no_run)
    assert engine.local_favourites_set == [(KEY, on)]


# ----------------------------------------------------------- Star an issue…


def _issues() -> dict[IssueKey, Any]:
    return {
        ROW_KEY: make_issue(1),
        OTHER_ROW_KEY: make_issue(9, repo=OTHER_REPO),
        OPEN_KEY: make_issue(2),
        CLOSED_KEY: make_issue(3, state="closed"),
    }


def _before() -> HubSnapshot:
    """Rows 1 and other#9; open issue 2 and closed issue 3 are cached, not listed."""
    rows = [
        make_row(key=ROW_KEY),
        make_row(
            key=OTHER_ROW_KEY,
            repo_name=RepoName("other"),
            title="Issue 9",
            url=f"https://github.com/{OTHER_REPO}/issues/9",
        ),
    ]
    return make_snapshot(rows=rows, issues=_issues())


def _after() -> HubSnapshot:
    """``_before`` plus issue 2 as a local favourite row."""
    rows = [
        *_before().rows,
        make_row(key=OPEN_KEY, title="Issue 2", selected_by=(LOCAL_FAVOURITES,)),
    ]
    return make_snapshot(rows=rows, issues=_issues())


@pytest.fixture(name="clipboard")
def fixture_clipboard(qapp: Any) -> Iterator[Any]:
    """The application clipboard, emptied for the test and restored afterwards."""
    del qapp
    from PySide6.QtWidgets import QApplication

    board = QApplication.clipboard()
    saved = board.text()
    board.setText("")
    yield board
    board.setText(saved)


def _window(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    *pending: HubSnapshot,
    runner: FakeActionRunner | None = None,
) -> tuple[Any, FakeEngine]:
    """Return a window showing ``_before`` and its engine, ``pending`` scripted next."""
    engine = FakeEngine(
        [_before(), *pending], runner, settings_path=tmp_path / "fav_hub.json"
    )
    window = make_hub_window(engine)
    shown = engine.emit_next()
    qtbot.waitUntil(lambda: window.model.snapshot is shown, timeout=2000)
    return window, engine


def _open(
    window: Any, engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> AddFavouriteDialog:
    from PySide6.QtWidgets import QApplication

    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    open_add_favourite_dialog(
        ActionResult(ok=True, payload=PAYLOAD), None, None, engine, _no_run
    )
    dialogs = window.findChildren(AddFavouriteDialog)
    assert len(dialogs) == 1
    dialog: AddFavouriteDialog = dialogs[0]
    assert dialog.isVisible()
    return dialog


def _combo_names(dialog: AddFavouriteDialog) -> list[str]:
    combo = dialog.repo_combo
    return [combo.itemText(i) for i in range(combo.count())]


def test_repo_combo_lists_payload_repos_and_defaults_to_the_first(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    assert _combo_names(dialog) == ["repo", "other"]
    assert dialog.repo_combo.currentIndex() == 0
    assert dialog.input.text() == ""


def test_repo_combo_defaults_to_the_selected_rows_repo(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    assert window.select_issue(OTHER_ROW_KEY)
    dialog = _open(window, engine, monkeypatch)
    assert dialog.repo_combo.currentText() == "other"
    assert dialog.selected_repo() == PAYLOAD.repos[1]


@pytest.mark.parametrize(
    ("text", "prefilled"),
    [
        (f"  https://github.com/{DEFAULT_REPO}/issues/2 ", True),
        ("https://example.com/owner/repo/issues/2", False),
        ("#2", False),
        ("some text", False),
    ],
)
def test_clipboard_prefills_only_an_issue_url(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
    text: str,
    prefilled: bool,
) -> None:
    clipboard.setText(text)
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    expected = text.strip() if prefilled else ""
    assert dialog.input.text() == expected


def test_ok_adds_selects_the_row_and_closes(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    window, engine = _window(qtbot, make_hub_window, tmp_path, _after())
    dialog = _open(window, engine, monkeypatch)
    finished: list[int] = []
    dialog.finished.connect(finished.append)

    dialog.input.setText("#2")
    dialog.ok_button.click()

    assert engine.local_favourites_set == [(OPEN_KEY, True)]
    assert not dialog.ok_button.isEnabled()
    qtbot.waitUntil(lambda: bool(finished), timeout=2000)
    from PySide6.QtWidgets import QDialog

    assert finished == [QDialog.DialogCode.Accepted.value]
    current = window.model.row_view(window.tree.currentIndex())
    assert current is not None and current.key == OPEN_KEY
    assert window.footer.message.text() != HIDDEN_MESSAGE


def test_row_not_listed_after_the_write_shows_the_hidden_message(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    finished: list[int] = []
    dialog.finished.connect(finished.append)

    dialog.input.setText(f"owner/repo#{OPEN_KEY[1]}")
    dialog.ok_button.click()

    qtbot.waitUntil(lambda: bool(finished), timeout=2000)
    assert engine.local_favourites_set == [(OPEN_KEY, True)]
    assert window.footer.message.text() == HIDDEN_MESSAGE


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("#3", "#3 is closed — not added"),
        ("#42", f"#42 not found in {DEFAULT_REPO}"),
        (f"https://github.com/{DEFAULT_REPO}/pull/2", "pull requests can't be added"),
        ("not a number", "not an issue: 'not a number'"),
    ],
)
def test_refused_input_stays_in_the_dialog(  # pylint: disable=too-many-arguments
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
    text: str,
    message: str,
) -> None:
    del clipboard
    window, engine = _window(qtbot, make_hub_window, tmp_path)
    dialog = _open(window, engine, monkeypatch)
    dialog.input.setText(text)
    dialog.ok_button.click()
    assert dialog.error.text() == message
    assert not engine.local_favourites_set
    assert dialog.isVisible()
    assert dialog.ok_button.isEnabled()


def test_failed_result_opens_no_dialog(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    open_add_favourite_dialog(
        ActionResult(ok=False, message="hub is stopping"), None, None, engine, _no_run
    )
    assert not window.findChildren(AddFavouriteDialog)


def test_wrong_payload_raises_type_error(tmp_path: Path) -> None:
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    with pytest.raises(TypeError, match="AddFavouritePayload"):
        open_add_favourite_dialog(
            ActionResult(ok=True, payload="nope"), None, None, engine, _no_run
        )


def test_falls_back_to_a_top_level_hub_window(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    from PySide6.QtWidgets import QApplication, QWidget

    window, engine = _window(qtbot, make_hub_window, tmp_path)
    other = QWidget()
    qtbot.addWidget(other)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: other))
    monkeypatch.setattr(
        QApplication, "topLevelWidgets", staticmethod(lambda: [other, window])
    )
    open_add_favourite_dialog(
        ActionResult(ok=True, payload=PAYLOAD), None, None, engine, _no_run
    )
    assert len(window.findChildren(AddFavouriteDialog)) == 1


def test_no_hub_window_opens_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qapp: Any
) -> None:
    del qapp
    from PySide6.QtWidgets import QApplication

    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: None))
    monkeypatch.setattr(QApplication, "topLevelWidgets", staticmethod(lambda: []))
    engine = FakeEngine(settings_path=tmp_path / "hub.json")
    open_add_favourite_dialog(
        ActionResult(ok=True, payload=PAYLOAD), None, None, engine, _no_run
    )


def test_view_menu_entry_opens_the_dialog(
    qtbot: Any,
    make_hub_window: Callable[..., Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    clipboard: Any,
) -> None:
    del clipboard
    from PySide6.QtWidgets import QApplication

    runner = FakeActionRunner(
        {"add_favourite_dialog": ActionResult(ok=True, payload=PAYLOAD)}
    )
    window, _engine = _window(qtbot, make_hub_window, tmp_path, runner=runner)
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    assert extensions.UI_ACTIONS["add_favourite_dialog"] is open_add_favourite_dialog
    entry = next(
        a for a in window.menu("View").actions() if a.text() == "Star an issue…"
    )
    entry.trigger()
    qtbot.waitUntil(
        lambda: len(window.findChildren(AddFavouriteDialog)) == 1, timeout=2000
    )
    (dialog,) = window.findChildren(AddFavouriteDialog)
    assert dialog.windowTitle() == "Star an issue"
