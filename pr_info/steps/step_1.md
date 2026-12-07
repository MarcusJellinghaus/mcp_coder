# Step 1 — `RepoSetting.disabled` and its use in `RepoDialog`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Write the tests first, then the code. Run pylint, mypy, the fast pytest set and
> the `hub_ui_integration` marker run; format; one commit.

## Precondition

The `hub_ui_integration` run needs PySide6 and pytest-qt. If the marker run skips
`tests/hub/ui/test_repo_dialog.py` because Qt is missing, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/settings_ui.py`
- `src/mcp_coder/hub/ui/repo_dialog.py`
- `tests/hub/core/test_settings_ui.py`
- `tests/hub/ui/test_repo_dialog.py`

## WHAT

```python
@dataclass(frozen=True)
class RepoSetting:
    ...
    tooltip: str | None = None
    disabled: Callable[[RepoName], str | None] | None = None
    """Why the setting is disabled for the repo, or ``None`` when enabled."""
```

`RepoDialog.__init__`, per (repo, setting):

```python
reason = setting.disabled(repo) if setting.disabled is not None else None
disabled = reason is not None or (
    payload.no_launch and key is not None and locked_by_no_launch(key)
)
tooltip = reason or setting.tooltip   # the reason replaces the tooltip
```

The label and the widget both get `tooltip` (as today with `setting.tooltip`).

## HOW

No new imports. The field is optional, so `SHOW` and all existing tests keep
working unchanged.

## DATA

`disabled(repo)` returns the reason text or `None`.

## Tests (first)

- `test_settings_ui.py`: `SHOW.disabled is None`; a fake `RepoSetting` with
  `disabled=lambda repo: "no executor" if repo == "a" else None` returns the reason
  for `a`, `None` for `b`.
- `test_repo_dialog.py` (already marked `hub_ui_integration`): with
  `REPO_SETTINGS` patched to `[SHOW, <toggle setting with that disabled callable>]`,
  the widget of repo `a` is disabled and its tooltip is the reason; repo `b` is
  enabled and shows `setting.tooltip`. With `no_launch=True` and a `repos.{repo}.bot`
  key both are disabled (the OR).
