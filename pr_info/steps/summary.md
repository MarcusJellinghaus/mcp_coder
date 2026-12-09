# Summary — Issue #1693: split `src/mcp_coder/workflow_steps/merge.py` (676 lines)

Part of epic #1629 ("split all files over 650 lines"). **Pure move**: no logic change.
Rules: `.claude/knowledge_base/refactoring_principles.md` and
`docs/processes-prompts/refactoring-guide.md`, plus the extra allowed edits named in issue #1693.

## Goal

Every touched file stays well below 650 lines. `merge.py` is split along two seams that are
already self-contained:

| Module | Contents | Approx. lines | Imports from `merge`? |
|---|---|---|---|
| `workflow_steps/merge_alerts.py` (new) | `AlertVerdict`, `AlertGateResult`, `_wait_for_code_scanning` (with `@log_phase("code_scanning_wait")`), `run_alert_gate` | ~165 | no |
| `workflow_steps/merge_finish.py` (new) | `_EXIT_1_LABELS`, `finish_merge_outcome`, `finish_auto_merge` | ~110 | `MergeOutcome` |
| `workflow_steps/merge.py` (kept) | `MergeReason`, `CiVerdict`, `MergeOutcome`, `is_real_green`, `check_ci_on_sha`, `resolve_merge_issue_number`, `pr_head_sha`, `_failed`, `_conflict_fields`, `_alert_check_failed`, `_check_alert_gate`, `squash_merge`, `run_auto_merge` | ~420 | — |

## Architectural / design changes

- **Dependency direction (no cycle):** `merge` → `merge_alerts` (for `run_alert_gate`);
  `merge_finish` → `merge` (for `MergeOutcome`). `merge_alerts` depends on nothing in `merge`.
  `_alert_check_failed` and `_check_alert_gate` stay in `merge.py` because they build
  `MergeOutcome`; moving them would create a cycle.
- **Responsibilities:**
  - `merge_alerts` — the code-scanning alert gate (CodeQL wait + alerts read). Neutral; used by
    auto-merge (`merge._check_alert_gate`) and `gh-tool merge-pr` (`cli/commands/merge_pr.py`).
  - `merge_finish` — the end of an auto-merge: final label, failure comment, exit code. Used by
    create-pr, fix-ci, fix-conflict and the hub merge action.
  - `merge` — the auto-merge decision itself (CI check, SHA guard, squash merge, one rebase retry).
- **Logging:** each new module gets its own `logger = logging.getLogger(__name__)`. Log records of
  the alert gate are now emitted by `mcp_coder.workflow_steps.merge_alerts`; messages are unchanged.
- **Phase logging:** `_wait_for_code_scanning` keeps its `@log_phase("code_scanning_wait")`
  decorator, so `merge_alerts.py` imports `log_phase`. `merge.py` keeps its `log_phase` import
  (`resolve_merge_issue_number`, `run_auto_merge`). The `finish_*` functions are not decorated.
- **Public API (`__all__`):** the moved names leave `merge.__all__`;
  `merge_alerts.__all__ = ["AlertGateResult", "run_alert_gate"]`;
  `merge_finish.__all__ = ["finish_auto_merge", "finish_merge_outcome"]`. No re-exports.
- **Architecture contracts:** none change. `.importlinter` and `tach.toml` treat
  `mcp_coder.workflow_steps` as one package with no contract inside it.
- **Tests:** patch targets follow the code. Tests that drive `run_auto_merge` with the real
  (unpatched) alert gate patch `PullRequestManager` / `CIResultsManager` in **both** `merge` and
  `merge_alerts`, passing the **same** mock object to both patches. `TestRunAlertGate` moves next
  to the other alert-gate tests in `test_merge_alerts.py`.

## How the move is done (KISS)

`move_symbol` dry runs showed its output needs rewriting almost everywhere (each new module would
import nearly every `merge` name incl. `logger` and `__all__` → cycle; call sites rewritten to
`merge_alerts.run_alert_gate(...)`; absolute import in the relative-import `merge_pr.py`). Epic
#1629's "Cross-cutting" section allows the fallback, so the move is done **by hand**: cut whole
top-level statements (decorator included) into the new files, write each header once, and edit the
consumer import lines. Import lists are verified by tools, not by hand: `run_ruff_check` (F401
unused), `run_mypy_check` (missing), `run_format_code` (ordering).

TDD note: this is a pure move with no new behaviour, so no new tests are written. The "test part"
of each step is retargeting the existing tests (patch strings, imports, `caplog` logger names) so
that they keep guarding the moved code; the test count must stay the same.

## Files created / modified

### Created
- `src/mcp_coder/workflow_steps/merge_alerts.py`
- `src/mcp_coder/workflow_steps/merge_finish.py`

### Modified — source
- `src/mcp_coder/workflow_steps/merge.py` (symbols removed, `__all__`, imports)
- `src/mcp_coder/cli/commands/merge_pr.py` (import of `run_alert_gate`, relative style)
- `src/mcp_coder/hub/core/actions/merge.py` (import of `finish_merge_outcome`)
- `src/mcp_coder/workflows/create_pr/post_creation.py` (import of `finish_auto_merge`)
- `src/mcp_coder/workflows/fix_ci/core.py` (import of `finish_auto_merge`)
- `src/mcp_coder/workflows/fix_conflict/core.py` (import of `finish_auto_merge`)

### Modified — tests
- `tests/workflow_steps/test_merge_alerts.py` (patch targets, `caplog` names; receives `TestRunAlertGate`, `GateMocks`, `_gate`)
- `tests/workflow_steps/test_merge_helpers.py` (temporary retarget in step 1; loses the gate tests in step 2)
- `tests/workflow_steps/test_merge_reasons.py` (patch targets)
- `tests/workflow_steps/test_merge_repo_url.py` (patch targets)
- `tests/workflow_steps/test_merge_finish.py` (import, `_MOD`)
- `tests/workflow_steps/test_phase_lines_rebase_merge.py` (import, patch targets of one test)
- `tests/workflows/fix_ci/test_output_lines.py` (two added patches)
- `tests/cli/commands/test_gh_tool_merge_pr.py` (import of `AlertGateResult`)

### Not modified
- `tests/workflow_steps/test_merge.py` — patches `merge._check_alert_gate`, which stays.
- `.importlinter`, `tach.toml`.

### Modified — docs / config
- `docs/hub/data-inventory/pr.md`, `docs/hub/data-inventory/repo.md` (`merge.py` → `merge_finish.py` in the `finish_auto_merge` rows; line numbers untouched)
- `docs/repository-setup/github.md` ("Code scanning alerts" row: `merge.py` → `merge_alerts.py`; the Actions-Read and Contents rows keep `merge.py`)
- `vulture_whitelist.py` (comment above `_._gate`: `test_merge_helpers.py` → `test_merge_alerts.py`)

## Steps

1. `step_1.md` — move the source into `merge_alerts.py` / `merge_finish.py`, update consumers,
   retarget every affected patch, update docs. One commit (tests break without the retargets).
2. `step_2.md` — move `TestRunAlertGate`, `GateMocks`, `_gate` into `test_merge_alerts.py`, clean
   up `test_merge_helpers.py`, update the vulture comment, run the final checks.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for `merge.py`, `merge_alerts.py`, `merge_finish.py`,
  `test_merge.py`, `test_merge_alerts.py`, `test_merge_finish.py`, `test_merge_helpers.py`,
  `test_merge_reasons.py`, `test_merge_repo_url.py`.
- Compact diff shows only moves, imports and the allowed edits.
- Same test count in `tests/workflow_steps/test_merge*.py`,
  `tests/workflow_steps/test_phase_lines_rebase_merge.py`,
  `tests/workflows/fix_ci/test_output_lines.py`. No patch target resolves to a name the code no
  longer calls through that module; no test patches `merge.PullRequestManager` alone while the
  gate runs.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports, tach pass.
