# Issue #1752 — Log level strategy doc + clearer fix-conflict / LLM rebase console output

## Goal

1. A short doc, `docs/architecture/logging.md`, that says which log level to use for what.
2. fix-conflict and the LLM rebase are the first adopters: the OUTPUT log tells what the run did,
   why, and how it ended — and a successful conflict → LLM run prints no WARNING / ERROR from
   mcp-coder code (Jenkins marks a build UNSTABLE on any `WARNING:` / `ERROR:` line).

Target OUTPUT of a successful conflict → LLM run (#4084):

```
Rebase 1/2: git-only rebase onto origin/main
Git-only rebase stopped on conflicts (likely in 2 file(s): src/a/theme.py, src/b/main_window.py) - aborted, branch unchanged
Rebase 2/2: LLM rebase onto origin/main
Resolving 2 conflicted file(s) via LLM: src/a/theme.py, src/b/main_window.py
Conflicts resolved (39s)
Force-pushed 1732-feat-hub-dark-mode (with lease)
Fix conflict: ok - LLM rebase, 2 file(s) resolved, no regressions (36m 0s, checks 28m 0s)
Successfully updated issue #1732 label: status-72:fixing-merge-conflict → status-10:pr-created
```

## Architectural / design changes

- **Levels are decided by the code that knows the consequence.** Libraries / step functions log
  expected outcomes at INFO at most; the workflow picks OUTPUT / WARNING / ERROR. Nothing in the
  module layering changes.
- **`run_rebase_workflow` gets mode-aware logging.** The existing `automated` flag now also gates
  levels:
  - `_end(..., automated=...)` (bound once with `functools.partial`): automated runs log
    `LLM rebase failed: <reason>` at OUTPUT for every non-zero exit; interactive `mcp-coder rebase`
    keeps `Aborted: <reason>` (OUTPUT) and ERROR for exit 2. Reason strings are unchanged.
  - Start line and check-stage lines (`Starting automated rebase...`, `Running baseline checks...`,
    `Verifying no regression...`) are INFO for automated runs, OUTPUT for interactive runs.
  - The success exit's reason becomes `Force-pushed <branch> (with lease)` (one OUTPUT line instead
    of `Force-pushing (with lease)...` + `Rebased and force-pushed onto origin/<base>`). This reason
    also lands in `RebaseOutcome.llm_detail` (review handoff's "LLM rebase" field) — accepted.
- **One new value type, `LlmRebaseStats`** (frozen dataclass in `workflow_steps/rebase.py`, because
  `RebaseOutcome` lives there and `workflow_steps` sits below `workflows`):
  `files_resolved: int`, `regressions_fixed: int`, `checks_seconds: float`.
  - `RebaseRunResult.stats: LlmRebaseStats | None = None` — set only on the force-push success exit.
  - `RebaseOutcome.llm_stats: LlmRebaseStats | None = None` — copied by `rebase_with_llm_fallback`
    on LLM success, zero stats when the LLM run returned `stats=None` (exit-0 no-op). On an `ok`
    outcome, `None` means "no LLM rebase ran" (git-only).
  - `files` is **not** reused (`_fail` labels `files` as "Uncommitted files").
- **`RebaseOutcome.branch_unchanged: bool = False`** — set by `_attempt_rebase_and_push` only when
  it verified, after a failed git-only rebase, that no rebase is in progress and HEAD equals the
  pre-rebase SHA. Drives the "- aborted, branch unchanged" phrase.
- **`_attempt_rebase_and_push` start line is caller-configurable**: keyword-only
  `start_level=logging.INFO`, `start_message="Rebasing onto origin/%s..."`. Defaults keep implement,
  create_pr and merge unchanged; `rebase_with_llm_fallback` passes OUTPUT and
  `Rebase 1/2: git-only rebase onto origin/%s`.
- **Check timing**: `_run_all_checks` runs requests one by one through `run_request` (instead of
  `run_binding`) and logs one INFO line per request with status, summary and duration. Its
  signature is unchanged; `run_rebase_workflow` sums the check time around its calls.
- **fix-conflict owns its end line.** `run_fix_conflict_workflow` measures its own duration, drops
  `Rebase result: <reason>`, and prints exactly one end line per verdict path, built from the
  verdict + `RebaseOutcome.llm_stats`. A small `reason → plain words` dict feeds both the WARNING
  end line and the failure banner's `Error:` (`<verdict> - <plain reason>`), so no git-only reason
  is invisible at OUTPUT. The shared failure banner stays fix-conflict's only failure report.
- Durations: `time.monotonic()` in the workflow, formatted with the existing
  `format_elapsed_time` (`workflow_utils/failure_handling.py`).

## Decisions taken in planning

| Topic | Decision |
|---|---|
| Stats container | One `LlmRebaseStats` dataclass shared by `RebaseRunResult` and `RebaseOutcome`; counts, not file tuples |
| Check time | Summed in `run_rebase_workflow` via a local helper around `_run_all_checks`; `_run_all_checks` signature unchanged |
| Force-push line | The success `_end(0, ...)` reason is `Force-pushed <branch> (with lease)`; no new `_end` level parameter |
| WARNING end line | One template for every not-ok outcome that GitHub does not report as conflicting (incl. `branch_moved`) |
| `branch_moved` | Prints two WARNINGs (existing `_check_branch_not_moved` warning + end line) — accepted |
| Auto-merge | End line printed before `run_auto_merge`, key facts end with `, auto-merge next` |
| Test mocks for LLM line sets | Reuse the `patched` fixture + helpers from `tests/workflows/rebase/conftest.py` (same top-level test package, allowed by the import-linter independence contract) |
| Test durations | Tests normalise durations with a regex instead of patching the clock |

## Files

Created:
- `docs/architecture/logging.md`

Modified (source):
- `src/mcp_coder/workflow_steps/rebase.py` — `LlmRebaseStats`, `RebaseOutcome.branch_unchanged`,
  `RebaseOutcome.llm_stats`, `_attempt_rebase_and_push(start_level, start_message)`
- `src/mcp_coder/workflows/rebase.py` — `_end(automated, stats)`, level gating, line wording,
  stats collection, `RebaseRunResult.stats`
- `src/mcp_coder/workflows/rebase_checks.py` — per-request timed INFO line
- `src/mcp_coder/workflows/rebase_session.py` — session file INFO line
- `src/mcp_coder/workflows/rebase_automated.py` — `Rebase 1/2`, stop line, `Rebase 2/2`, stats copy
- `src/mcp_coder/workflows/fix_conflict/core.py` — end lines, plain reasons, banner message, duration

Modified (docs):
- `docs/cli-reference.md` (line 69), `docs/README.md` ("Architecture & Design")

Modified (tests):
- `tests/workflows/rebase/test_checks.py`, `test_session.py`, `test_workflow.py`,
  `test_workflow_regression.py`, `test_workflow_safety_net.py`, `test_rebase_automated.py`
- `tests/workflow_steps/test_rebase.py`
- `tests/workflows/fix_conflict/test_output_lines.py`, `test_core.py`

## Steps

1. Doc `docs/architecture/logging.md` + links
2. Per-request check lines and session file line (INFO)
3. `run_rebase_workflow` levels and wording
4. `LlmRebaseStats`, check time, `Conflicts resolved` line
5. `_attempt_rebase_and_push`: configurable start line + `branch_unchanged`
6. `rebase_with_llm_fallback`: `Rebase 1/2`, stop line, `Rebase 2/2`, stats on the outcome
7. fix-conflict end lines, plain reasons in the banner, output-line tests

## Out of scope

mcp-workspace's `Skipping rebase: merge conflicts detected` WARNING (mcp-workspace#483), empty
pytest marker groups (mcp-tools-py#328), other workflows' start / end lines (#1753 and later),
the existing ERROR lines on LLM-rebase failure paths, the label line and `Skipped set-status`.
