# Step 3 — Help → Copy diagnostics… and docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Steps 1–2 (`src/mcp_coder/hub/core/diagnostics.py` with `build_diagnostics`) are done.
> Update `tests/hub/ui/test_window_chrome.py` first, then add Help → Copy diagnostics… to
> `src/mcp_coder/hub/ui/window_chrome.py` and the docs note to `docs/hub/data-model.md`.
> Run the project's checks for the changed modules (the window tests carry the
> `hub_ui_integration` marker and need only local Qt — run them) and make them pass; one commit.

## WHERE

- Modify: `src/mcp_coder/hub/ui/window_chrome.py`
- Modify: `tests/hub/ui/test_window_chrome.py`
- Modify: `docs/hub/data-model.md`

## WHAT

```python
class WindowChrome(WindowActions):
    def _build_help_menu(self) -> None: ...   # Legend, Copy diagnostics…, About…
    def show_diagnostics(self) -> None: ...
```

## HOW

- Imports in `window_chrome.py`: `LOG_BUFFER_ID`, `RingBufferHandler` from
  `..core.log_buffer`; `LOG_TAIL_LINES`, `NO_SNAPSHOT_TEXT`, `build_diagnostics` from
  `..core.diagnostics`.
- `_build_help_menu` adds `"Copy diagnostics…"` between Legend and About…, wired like the
  others: `triggered.connect(partial(self._on_view_entry, self.show_diagnostics))`.
- Update the module and class docstrings that list the Help entries.

## ALGORITHM

```
snapshot = self.model.snapshot
if snapshot is None: text = NO_SNAPSHOT_TEXT
else:
    handler = self._engine.log_handlers.get(LOG_BUFFER_ID)
    tail = handler.snapshot_since(0)[-LOG_TAIL_LINES:] if isinstance(handler, RingBufferHandler) else None
    text = build_diagnostics(snapshot, current_about().text, tail, self._engine.settings.snapshot(), self._columns)
show_text_dialog("Diagnostics", text, self, copy=True)
```

## DATA

- No new data types; the dialog shows the string from `build_diagnostics` (or
  `"no snapshot yet"`), Copy puts exactly that on the clipboard.

## Tests (`tests/hub/ui/test_window_chrome.py`, updated first)

- `test_help_about_opens_the_about_dialog`: Help actions are exactly
  `["Legend", "Copy diagnostics…", "About…"]`.
- New test: a `FakeEngine([make_snapshot(rows=[make_row()])], settings_path=tmp_path / "hub.json")`
  window; trigger Copy diagnostics… before `emit_next()` → a visible dialog titled
  `"Diagnostics"` whose `QPlainTextEdit` text is `"no snapshot yet"` and which has a `Copy`
  button; close it, `engine.emit_next()`, wait until `window.model.snapshot` is set,
  trigger again → text starts with `"# mcp-coder hub diagnostics"` and contains
  `"log buffer unavailable"` (`FakeEngine.log_handlers` is empty). Close the dialogs in
  `finally`.
- New test (production log path): a `RingBufferHandler()` that has handled one
  `logging.LogRecord` with message `"diag probe api_token=PLANTED_SECRET_123"`, put into
  `engine.log_handlers[LOG_BUFFER_ID]` before the window is built; `engine.emit_next()`, wait
  until `window.model.snapshot` is set, trigger Copy diagnostics… → the dialog text contains
  `"diag probe"` and does not contain `"PLANTED_SECRET_123"` or `"log buffer unavailable"`.
  Close the dialog in `finally`.

## Docs (`docs/hub/data-model.md`)

After the notifications paragraph of §4.11, add a short paragraph "Diagnostics export":
Help → Copy diagnostics… renders the last applied snapshot with `build_diagnostics`
(`hub/core/diagnostics.py`) as Markdown plus one JSON block of the same structure; enums by
name, keys as `owner/repo#N` / part names; sensitive keys and tokens redacted (commit SHAs
kept); values only for the whitelisted global facts, counts for large ones (`LAUNCH_PREVIEW`
and `STATUS_ROWS` values never); rows capped at 500 (attention ≥ yellow first); hidden-row
counts by Show / column filters; last 200 log lines.
