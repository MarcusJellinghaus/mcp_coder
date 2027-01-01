# #2046: Detect open VS Code windows on macOS; hold back where windows can't be checked

## Goal

On macOS and Linux an open session looks closed, so the hub deletes or restarts it.
Three changes fix this; Windows with a working pywin32 stays unchanged.

1. A running `session_setup` process makes a session active (macOS, Linux).
2. Where windows can't be checked, automatic DELETE and RESTART are held.
3. macOS gets real window detection: a silent check of VS Code's open files, and
   `code --status` only right before an action.

The issue is the specification. The steps say where and how; on a conflict the issue wins.

## Design changes

### New signals (`DetectionSignals`, all defaulted)

| Field | Meaning |
|---|---|
| `setup_match: bool` | a setup process runs for this folder |
| `windows_uncheckable: bool` | automatic DELETE / RESTART must be held |
| `window_check: WindowCheck \| None` | macOS result `closed` / `possibly_open` / `cant_tell`; `None` elsewhere |
| `window_remembered: bool` | `title_match` comes from a remembered "listed" answer |

All four appear in the audit record and in `_log_assessment`.

### Decision layer (pure)

- New `LivenessRule.SETUP`, checked directly after `title_match`.
- `decide` gets `windows_uncheckable` and two separate flags, `user_requested` and
  `skip_time_guard`. `decision_after_wait` / `would_delete` set only the latter.
- Reason of a held action: `can't check for an open window`.

### macOS window detection

- One new module, `macos_windows.py`: silent check, `code --status`, memory. It does not
  match titles and does not import `detection.py`.
- The memory holds three answers per folder: **listed** (until replaced), **can't tell**
  (30 min), **action failed** (30 min, macOS only). "Not listed" removes the entry, except
  an "action failed" one. A silent "closed" removes any entry.
- Asking happens inside `build_assessments`, only when the caller passes a `WindowAsker`.
  The regular poll passes none, so it can never start `code --status`. The asker is one
  object per run and reuses one answer for 60 s.

### Cleanup

- One function decides whether a queued `.to_be_deleted` folder may be deleted:
  yes with pywin32, on macOS only on `closed`, otherwise no.
- `delete_session_folder(..., queue_on_failure=False)` for a failed Force-delete where
  windows can't be checked.

### Hub texts

In `session_action`: "deletes automatically" = Launch interactive on **and** windows
checkable. The existing "off" texts then apply.

## Files

### Created

- `src/mcp_coder/workflows/vscodeclaude/macos_windows.py`
- `tests/workflows/vscodeclaude/test_macos_windows.py`
- `tests/workflows/vscodeclaude/_code_status_samples.py`
- `tests/workflows/vscodeclaude/test_assessment_window_asking.py`

### Modified (`src/mcp_coder/`)

- `workflows/vscodeclaude/`: `types.py`, `detection.py`, `assessment.py`,
  `assessment_layers.py`, `cleanup.py`, `cycle.py`, `session_restart.py`, `session_reopen.py`
- `hub/core/`: `actions/sessions.py`, `assess/session_action.py`,
  `assess/interactive_session.py`, `cycles/interactive_launch.py`, `cycles/interactive_ops.py`

### Modified (tests and docs)

- `tests/workflows/vscodeclaude/`, `tests/hub/` (new cases; existing tests pin whether
  windows can be checked, because CI runs on Linux)
- `docs/coordinator-vscodeclaude.md`, `README.md`, `docs/hub/architecture.md`,
  `docs/hub/data-model.md`, `docs/hub/data-inventory/row-view.md`,
  `docs/hub/data-inventory/session.md`, `docs/hub/open-decisions.md`

## Steps

1. [Setup process counts as open](step_1.md)
2. [Fallback in decisions](step_2.md)
3. [Fallback in queued-delete retry and Force-delete](step_3.md)
4. [Fallback hub texts](step_4.md)
5. [macOS module: silent check and `code --status`](step_5.md)
6. [Wire in the silent check](step_6.md): "possibly open" is still held
7. [Ask VS Code and remember the answer](step_7.md)
8. [Force-delete on macOS](step_8.md)
9. [Docs](step_9.md)

Steps 6 and 7 are ordered so that no intermediate state acts on a window without asking.

## Open items for the owner

- **Real `code --status` output from a Mac** (one with a session window, one with no
  folder window). The issue asks for recorded fixtures; the implement run can't record
  them. Without it, step 5 uses hand-written samples: the `Window (...)` line is quoted in
  the issue, but the process-list header `CPU %  Mem MB  PID  Process` is **unverified**.
  If it is wrong, closed windows read as "can't tell" and are never cleaned up, while all
  tests pass. Remove secrets from the output before sharing.
- **After merge** (from the issue): on a Mac, open a session, exit Claude, keep the window
  open (folder stays), then close it (hub cleans up or restarts).

## Interpretations to check in plan review

- "Can't tell" freezes `inactive_since` / `last_active` only for sessions assessed closed.
  An active one still clears its stamp, so it can't be deleted the moment Claude exits.
- The 30-minute wait after a failed action affects only the launch cycle, not hub texts or
  reopening by hand.
