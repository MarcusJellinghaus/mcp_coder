# Summary — #1848 feat(hub): slimmer Copy diagnostics

## Goal

Help → Copy diagnostics (`build_diagnostics`, `hub/core/diagnostics.py`) gets
much smaller and gains the link data needed to explain a work group:

- one format: the fenced JSON block only, after the `# mcp-coder hub diagnostics` header;
- stall records condensed where they are written (`hub.log`, log dock and export all shrink);
- row entries without repeats and without empty values;
- link data: `components`, `headers` and the raw link fields of every member of a shown row's group.

## Architectural / design changes

1. **New Qt-free module `hub/core/stall_text.py`.** Holds what the stall logger
   (`hub/ui/stall.py`, PySide6) and the export (`hub/core/diagnostics.py`) share:
   `STALL_LOGGER` (moved from `hub/ui/stall.py`; value unchanged, `"mcp_coder.hub.ui.stall"`),
   the message format, the `UI stalled N ms` parser, the idle check and the stack formatter.
   This keeps the `hub_core_ui_free` import-linter contract: `hub/core` never imports `hub/ui`.
   `stall_text` imports only the stdlib and `hub/core/workers.py` (for `DaemonWorkers._loop`);
   it must not import `diagnostics` (diagnostics imports it).
2. **Stack format of a stall record:**
   - one line per frame: `<last two path parts>:<line> <function>: <source line>`;
   - every stack is printed **innermost frame first** (header `--- <name> --- (innermost first)`),
     so the single size cap (a plain text cut at `MAX_STALL_TEXT`) only ever drops outer frames
     and later threads — the frame that was running always survives;
   - UI thread: frames inside `app.exec()` only — the walk from the innermost frame stops at the
     frame whose code object is `loop_code` (`run_hub.__code__`, passed to `StallWatch`);
     nothing below it → the one line `UI at app.exec() (Qt/C++ or GIL wait)`;
     `loop_code` not on the stack → the full stack;
   - a `hub-*` thread whose top frame's code is `threading.Condition.wait` (covers `Event.wait`,
     `Queue.get`) or `DaemonWorkers._loop` (blocked in C `SimpleQueue.get`) → one line
     `--- <name> --- idle`; other `hub-*` threads keep their full stack.
3. **`build_diagnostics` output is JSON only.** The Markdown renderers (`_markdown`, `_bullet`,
   `_scalar`) are deleted. A `stalls` entry (`{"count", "max_ms"}` of the stall records in the
   exported tail) is added before `log_tail`.
4. **Row entries** replace the `details` text by the structured fields `attention`,
   `attention_reasons`, `why`, `selected_by`, `hold_reasons`; drop the cells that repeat other
   fields (`status`, `repo`, `issue`, `work_order`); omit `None`, `""` and empty containers.
   `row_details_text()` is unchanged (the Details dialog uses it).
5. **`to_jsonable` writes issue keys as text:** an `(str, int)` tuple becomes `owner/repo#N`
   (as mapping keys already did). The `groups` tree keys, `components` and `headers` thereby
   share one spelling and can be cross-referenced, with no dedicated tree walker.
6. **Links** add `components` (group key → member keys), `headers` (group key → header key or
   `null`) and `members`: for each member of every work group containing a shown row,
   `is_parent` plus its raw `parent`, `sub_issues`, `blocked_by` copied field by field from
   `snapshot.issues` (`None` = not fetched stays distinct from `[]`; issue bodies never pass
   through `to_jsonable`). Both edge sides are visible: a parent's `sub_issues` and a child's `parent`.

Redaction (`clean`, `scrub_text`) and `MAX_TEXT` are unchanged.

## Files

Created:

- `src/mcp_coder/hub/core/stall_text.py`
- `tests/hub/core/test_stall_text.py`

Modified:

- `src/mcp_coder/hub/ui/stall.py` — uses `stall_text`; `StallWatch(loop_code=...)`
- `src/mcp_coder/hub/ui/app.py` — passes `loop_code=run_hub.__code__`
- `src/mcp_coder/hub/core/diagnostics.py` — JSON only, `stalls`, row fields, issue-key text, links
- `tests/hub/ui/test_stall.py` — idle hub thread now one line (fixture waits for `Condition.wait`)
- `tests/hub/builders.py` — `wait_for_top_frame` thread-poll helper
- `tests/hub/core/test_diagnostics.py` — format, rows, stalls, links, issue-key text
- `docs/hub/architecture.md` — U7 stall logger
- `docs/hub/data-model.md` — diagnostics export paragraph

## Steps

1. Condensed stall records: `stall_text.py`, wired into `hub/ui/stall.py` and `run_hub`.
2. Diagnostics JSON only, slim rows, stall summary.
3. Diagnostics link data and issue keys as text.
