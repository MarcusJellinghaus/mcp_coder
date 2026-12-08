# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`src/mcp_coder/workflows/vscodeclaude/session_reopen.py:134` — low — The dirty-folder path calls `launch_vscode` without the try/except that the RESTART path has. If the launch fails, the raw exception goes to the engine instead of coming back as a `ReopenResult(False, "launch failed: …")` message.
`src/mcp_coder/workflows/vscodeclaude/session_reopen.py:127` — low — The dirty-folder path skips the "repo not in config" check that `restart_closed_sessions` applies. A dirty session of a repo that is no longer configured gets reopened, while a clean session of the same repo is refused.
`src/mcp_coder/workflows/vscodeclaude/session_reopen.py:72` — low — The refusal for an open native blocker reads "on hold: blocked by an open issue". The issue's example is "on hold: blocked by #N", so the blocker number is missing.
`src/mcp_coder/hub/core/assess/interactive_session.py:95` — low — Under `--no-launch`, a closed session that could otherwise be reopened gets `open_mode=None` and `refusal=None`. Double-clicking its Session cell then does nothing and shows no footer message.
`src/mcp_coder/hub/ui/delegate.py:356` — low — `link_clicked` fires on any left-button release over a link, even when the press started somewhere else. A drag-select that ends on an Issue, PR or Jenkins link opens that link.
`src/mcp_coder/hub/ui/repo_dialog.py:298` — low — The Repos table reads the zoom only once, when the dialog is built. Ctrl+=/-/0 and Ctrl+wheel do nothing inside the dialog, and zooming the main window does not update an open dialog. §1 says zoom applies to the Repos table.

**Decisions**:

tasks

- In src/mcp_coder/workflows/vscodeclaude/session_reopen.py around line 134, wrap the dirty-folder `launch_vscode` call in the same try/except the RESTART path uses, so a failure returns `ReopenResult(False, "launch failed: …")` instead of raising. Add a unit test where `launch_vscode` raises.
- In src/mcp_coder/workflows/vscodeclaude/session_reopen.py around line 127, apply the same 'repo not in config' check that `restart_closed_sessions` uses before reopening a dirty session, so a dirty session of an unconfigured repo is refused the same way as a clean one. Add a unit test for this case.
- In src/mcp_coder/workflows/vscodeclaude/session_reopen.py around line 72, change the open-native-blocker refusal to name the blocker, e.g. "on hold: blocked by #N" as the issue's example shows. Update or add a test that asserts the number is in the message.
- In src/mcp_coder/hub/core/assess/interactive_session.py around line 95, under `--no-launch` give a closed session that could otherwise be reopened a refusal message (e.g. "launch disabled (--no-launch)"), so double-clicking its Session cell shows a footer message instead of doing nothing. Add a test.
- In src/mcp_coder/hub/ui/delegate.py around line 356, emit `link_clicked` only when the left-button press and release both land on the same link (track the pressed link on press and compare on release), so a drag-select that ends on a link does not open it. Add a test.
- In src/mcp_coder/hub/ui/repo_dialog.py around line 298, make the Repos table follow zoom live: apply zoom changes from the main window to an open dialog, and handle Ctrl+=/-/0 and Ctrl+wheel inside the dialog, as §1 requires. Add a test.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

`docs/hub/open-decisions.md:17` — low — D-03 still gives the column order as "Issue, Title, Repo, …". The code (`columns/basic.py` orders 10/20/30) and R-10 in `docs/hub/requirements.md` use Repo, Issue, Title, as the issue requires. The two docs now contradict each other.
`src/mcp_coder/hub/ui/main_window.py:56` — low — The Title column id `"title"` is defined three times: `_TITLE_COLUMN` here, `FLEX_COLUMN` in `src/mcp_coder/hub/ui/persistence.py:39` and `_TITLE` in `tree_model.py`. The tree decoration, the fit-to-screen logic and the "width is never saved" rule all depend on these staying equal. `main_window` should reuse `persistence.FLEX_COLUMN` instead of keeping its own copy.

**Decisions**:

tasks

- In docs/hub/open-decisions.md line 17, update D-03's column order to start with Repo, Issue, Title, matching R-10 in docs/hub/requirements.md and the 10/20/30 order in columns/basic.py.
- In src/mcp_coder/hub/ui/main_window.py line 56, remove the local `_TITLE_COLUMN` constant. Import and use `FLEX_COLUMN` from src/mcp_coder/hub/ui/persistence.py instead, so the Title column id is defined in one place for the fit-to-screen logic and the rule that the Title width is never saved.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
