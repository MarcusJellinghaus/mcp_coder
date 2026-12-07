# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

`src/mcp_coder/hub/core/notify.py:64` — medium — `diff` always uses `row.attention_reasons[0]` as the notification reason. `raise_attention` (`assess/base.py:48`) adds reasons in contributor order and does not record their level. When a row already has a yellow reason and a later contributor raises it to red or dark red, the toast and log line show the yellow reason instead of the cause of the rise. The tests only cover empty or single-reason rows. Fix: join all reasons, or record a level with each reason and pick the one that set the final level.
`src/mcp_coder/hub/ui/app.py:60` — low — Not tested or probed: inferred from how Qt saves geometry. With `--minimized` and a tray the window may never be shown, but `on_quit` still calls `window.save_state()`. On Windows, `saveGeometry()` on a never-shown window has no frame information, so each such run can overwrite `hub.json` `window` with slightly shifted geometry. Fix: skip the window-geometry save when the window was never shown, or check it in the Windows UAT.
`src/mcp_coder/config/label_config.py:219` — low — `_validate_ignore_labels(ignore_labels, ...)` now also validates `hub_labels`, but the function name and parameter still say "ignore". Rename the private helper (e.g. `_validate_label_list(labels, kind, flag)`); it costs no extra lines.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/notify.py:64, stop using only row.attention_reasons[0] as the notification reason. The toast and the log line must reflect what raised the row to red or dark red. Either join all attention_reasons (for example with "; "), or record a level with each reason in raise_attention (assess/base.py:48) and use the reason that set the final level. Add a test in which a row has a yellow reason first and a later contributor raises it to red, and assert that the red cause appears in the notification text.
- Rename the private helper _validate_ignore_labels in src/mcp_coder/config/label_config.py:219, and its ignore_labels parameter, to neutral names such as _validate_label_list(labels, kind, flag). It now validates hub_labels as well. Update every call site and test that refers to it.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
