# #1588: Keep the scheduled coordinator job — record the decision, align the docs

Part of epic #1647 (step P2). Docs only.

## Goal

- Record that the scheduled `mcp-coder coordinator --all` Jenkins job stays.
- Remove every statement that it is, or may be, removed or replaced by the hub.
- Correct the dispatch lock statements, two command names and one log level.

## Architectural / design changes

No code, interface or configuration change. One design decision changes:

- **Before:** the hub replaces the scheduled job; Phase 2 may remove the job and the
  `coordinator` CLI.
- **After (D-32):** two supported drivers of the same dispatch cycle
  (`workflows/coordinator`) under one dispatch lock: the scheduled job and the hub's
  Launch bot. The CLI, config names and Jenkins API user stay. No service mode and no
  headless hub (D-27; the read-only `watch` engine of D-31 is unaffected).

The reasons are written once, in D-32. Other places point to it.

## Facts the corrected text relies on (checked in the code)

| Fact | Source |
|---|---|
| Only `run_dispatch_cycle` logs the lock path (`Dispatch lock acquired`, INFO) | `workflows/coordinator/cycle.py` |
| The hub keeps `mcp_coder.workflows.coordinator` at WARNING, so that line is muted | `hub/ui/app.py` (`BOT_QUIET_LOGGERS`) |
| No code compares lock paths | search of `src/` |
| In the hub, only the Launch bot cycle and "Hand to bot" take the lock | `hub/core/cycles/launch_bot.py`, `hub/core/actions/hand_to_bot.py` |
| The skipped-issue line is a WARNING per repo and trust status | `_log_skipped_issues` in `cycle.py` |

## Files to modify

No files or folders are created outside `pr_info/`.

- `docs/hub/open-decisions.md`
- `docs/hub/requirements.md`
- `docs/hub/architecture.md`
- `docs/hub/README.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`
- `docs/coordinator-vscodeclaude.md`
- `docs/repository-setup/jenkins.md`
- `docs/repository-setup/github.md`

## Constraints

- No change to code or code strings. Keep the hub warning "disable it to let the hub
  dispatch" and the log line "coordinator run skipped", also where the docs quote it.
- `docs/configuration/config.md` stays unchanged.
- Sentences naming both the vscodeclaude CLI and the job: keep the vscodeclaude half
  (#1587 handles it).
- Don't write that the hub and the job share the GitHub budget file: the low-budget
  skip applies to the job only.

## Steps

One step, one commit: [step_1.md](step_1.md). The change is small, and the files
overlap across its parts.
