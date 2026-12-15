# Summary — #1890: one rebase step in `workflow_steps`, `mcp-coder rebase` as a thin command

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.
Moves follow `.claude/knowledge_base/refactoring_principles.md`.

## Goal

Rebasing gets the layering of `docs/architecture/workflows.md`: one package in the
shared step layer (`workflow_steps/rebase/`) with a public interface and one result
type (`RebaseOutcome`); `mcp-coder rebase` is a thin script on top that maps the
outcome to exit code 0 / 1 / 2. Behaviour stays identical.

## Architectural / design changes

### Before

| What | Where | Result type |
|---|---|---|
| Git-only rebase + push | `workflow_steps/rebase.py` `_attempt_rebase_and_push` | `RebaseOutcome` |
| LLM rebase engine (C901 36) | `workflows/rebase.py` `run_rebase_workflow` + 6 sibling modules | `RebaseRunResult` |
| Git-only, then LLM | `workflows/rebase_automated.py` `rebase_with_llm_fallback` | maps `RebaseRunResult` → `RebaseOutcome` (7 `replace` calls) |
| CLI | `cli/commands/rebase.py` | returns `RebaseRunResult.exit_code` |

Private names (`_attempt_rebase_and_push`, `_poll_mergeable_state`, `_reset_hard`,
`_check_branch_not_moved`) are imported across modules; a step-like function
(`rebase_automated`) sits in `workflows` because it calls a "workflow".

### After

```
workflow_steps/rebase/
  __init__.py      public API only (re-exports, no logic)
  git_only.py      old workflow_steps/rebase.py, moved whole: RebaseOutcome (+ needs_human),
                   LlmRebaseStats, reason texts, attempt_rebase_and_push,
                   rebase_and_push_or_reset, poll_mergeable_state, private git helpers
  engine.py        old workflows/rebase.py: run_llm_rebase, as named steps (C901 <= 15)
  fallback.py      old workflows/rebase_automated.py: rebase_with_llm_fallback
  checks.py        old workflows/rebase_checks.py
  conflicts.py     old workflows/rebase_conflicts.py
  guards.py        old workflows/rebase_guards.py
  permissions.py   old workflows/rebase_permissions.py
  prompt.py        old workflows/rebase_prompt.py
  session.py       old workflows/rebase_session.py
```

- **Public API** (`workflow_steps/rebase/__init__.py`, re-exports only):
  `RebaseOutcome`, `RebaseReason`, `LlmRebaseStats`, `PLAIN_REASONS`, `WARN_REASONS`,
  `BRANCH_MOVED_REASON`, `BRANCH_MOVED_NEXT_STEP`, `plain_reason`,
  `rebase_outcome_line`, `comment_reason`, `attempt_rebase_and_push`,
  `rebase_and_push_or_reset`, `poll_mergeable_state`, `rebase_with_llm_fallback`,
  `run_llm_rebase` (from step 4; `run_rebase_workflow` before), `rebase_settings_file`.
  Step 2 exports the `git_only` names; step 3 adds the engine, fallback and
  `rebase_settings_file`.
  Because the package exports nothing else, a stale patch of a private name through
  the package fails with `AttributeError`. Tests always patch the **defining module**
  (e.g. `mcp_coder.workflow_steps.rebase.git_only.get_full_status`,
  `…rebase.git_only.attempt_rebase_and_push`) or the caller's module, never a name
  through the package: a public name patched there resolves but replaces nothing.
- **Private names stay private inside the package** (decision 10): `engine.py` keeps
  importing `_check_branch_not_moved` / `_reset_hard` from `git_only.py`.
- **New helper** `rebase_and_push_or_reset(project_dir, branch, prefix, *, suffix="", warn=True)`
  (from #1889): reads HEAD, runs the git-only rebase, logs the outcome line when not
  ok, then resets to that HEAD on `push_failed`. Used by `create_pr` pre / post
  creation and `workflow_steps/merge.py`. `implement` keeps `attempt_rebase_and_push`
  (it deliberately keeps a rebased, unpushed branch).
- **One result type.** `RebaseOutcome` gains `needs_human: bool = False`.
  `RebaseRunResult` is deleted. Engine exits map to:
  - push rejected or branch-check error → `push_failed`;
  - branch moved → `branch_moved`;
  - no-op or success → `ok` (success carries `llm_stats`);
  - anything else → `rebase_failed`, with `needs_human=True` at today's exit-1 sites;
  - today's `reason` text → `llm_detail`.
  `_end` keeps today's logging ("LLM rebase failed:" automated; "Aborted:" at OUTPUT
  for needs-human and a rejected push; ERROR for other failures). The engine
  outcome leaves `base_branch` / `base_sha` unset; the fallback takes them from the
  git-only outcome as today.
- **Fallback** keeps a small merge (decision 9): engine `push_failed` / `branch_moved`
  → that reason, `files=()`, `branch_unchanged=False`; other engine failure → keep
  the git-only reason, `files`, `branch_unchanged`, add `llm_detail`; engine ok →
  plain push, then `ok` with `files=()`, `branch_unchanged=False`,
  `llm_stats = engine stats or LlmRebaseStats(0, 0, 0.0)`. The `.mcp-coder`
  gitignore probe stays here.
- **Thin CLI.** `cli/commands/rebase.py` runs `run_llm_rebase` inside
  `rebase_settings_file(..., "rebase", ...)` and returns `exit_code(outcome)`:
  ok → 0, `needs_human` → 1, otherwise 2. No runtime, no `WorkflowAbort`, no direct
  git / LLM imports; it joins the `workflow_scripts` import contract.
- **Engine as named steps** with a private state dataclass `_Run` (replaces the
  `run_checks` closure and `partial(_end)`): guards, no-op check, first branch check,
  baseline, rebase with conflict loop (per-stop helper), regression fix loop,
  finish (corroboration, second branch check with restore, push); the orchestrator
  keeps the `try` / `except` / `finally` abort safety net. `noqa: C901` removed.
- **Unchanged:** phase names (`rebase`, `rebase_llm`, `mergeable_wait`), prompt texts,
  console lines, least-privilege settings and bindings (`rebase` / `rebase_automated`),
  `--force-with-lease`, restore on moved branch / rejected push, the fallback's plain
  push, the `/rebase` skill, "/rebase abort rule 4/5" comments.

## Steps

1. Public interface in place: rename to `attempt_rebase_and_push` / `poll_mergeable_state`,
   add `rebase_and_push_or_reset`, switch callers.
2. Move, part 2a (pure move): `workflow_steps/rebase.py` → `workflow_steps/rebase/git_only.py`
   + package `__init__.py`; its tests → `tests/workflow_steps/rebase/test_git_only*.py`.
3. Move, part 2b (pure move): the eight `workflows/rebase*.py` modules into the package;
   `tests/workflows/rebase/` → `tests/workflow_steps/rebase/` (renamed to mirror the
   modules); shared scaffolding → `tests/rebase_fixtures.py`.
4. One result type and the thin CLI.
5. Engine as named steps (C901 ≤ 15).

## Files and folders

### Created

- `src/mcp_coder/workflow_steps/rebase/__init__.py`
- `src/mcp_coder/workflow_steps/rebase/{git_only,engine,fallback,checks,conflicts,guards,permissions,prompt,session}.py` (moved files)
- `tests/workflow_steps/rebase/__init__.py` (new, step 2), `tests/workflow_steps/rebase/conftest.py` (moved, step 3)
- `tests/workflow_steps/rebase/test_git_only*.py` (step 2; from `tests/workflow_steps/test_rebase*.py`,
  e.g. `test_rebase.py` → `test_git_only.py`, `test_rebase_guards.py` → `test_git_only_guards.py`)
- `tests/workflow_steps/rebase/test_*.py` (step 3; from `tests/workflows/rebase/`:
  `test_rebase_automated.py` → `test_fallback.py`, `test_rebase_permissions.py` →
  `test_permissions.py`, `test_workflow*.py` → `test_engine*.py`, the rest keep their names)
- `tests/workflow_steps/test_rebase_or_reset.py` (step 1; becomes
  `tests/workflow_steps/rebase/test_git_only_or_reset.py` in step 2)
- `tests/rebase_fixtures.py` (step 3; orchestrator scaffolding shared with `fix_conflict` tests)

### Deleted (by move)

- `src/mcp_coder/workflow_steps/rebase.py`
- `src/mcp_coder/workflows/rebase.py`, `rebase_automated.py`, `rebase_checks.py`, `rebase_conflicts.py`, `rebase_guards.py`, `rebase_permissions.py`, `rebase_prompt.py`, `rebase_session.py`
- `tests/workflows/rebase/` (all files)
- `tests/workflow_steps/test_rebase*.py` (7 files; `test_phase_lines_rebase_merge.py` stays)

### Modified

- `src/mcp_coder/cli/commands/rebase.py`, `cli/commands/merge_pr.py`, `cli/workflow_parsers.py`
- `src/mcp_coder/workflows/implement/core.py`, `create_pr/pre_creation.py`, `create_pr/post_creation.py`, `fix_conflict/core.py` (or `fix_conflict/steps.py` if #1889 landed), `review/steps.py`
- `src/mcp_coder/workflow_steps/merge.py`
- `.importlinter` (`workflow_scripts` contract)
- `vulture_whitelist.py` (comments naming moved test paths)
- Tests that import or patch rebase names: `tests/cli/commands/test_rebase.py`, `test_gh_tool_merge_pr.py`; `tests/workflows/{implement,create_pr,fix_conflict,review}/…`; `tests/workflow_steps/test_merge*.py`, `test_phase_lines_rebase_merge.py`; `tests/workflow_utils/test_phase_lines_shared.py`
- Docs: `docs/hub/data-inventory/pr.md` (step 1), `docs/architecture/toolkit-interface.md` (step 3), `docs/cli-reference.md` and `docs/architecture/logging.md` (step 4, only if they name `RebaseRunResult` / `run_rebase_workflow`), `docs/architecture/workflows.md` and `docs/architecture/architecture.md` (step 5)

### Checked, no change needed

The issue lists these under "Docs and help to update"; none names a moved module,
a renamed function or the exit codes, so they stay as they are:

- `docs/configuration/toolkits.md` — describes the `rebase` / `rebase_automated`
  bindings and which commands use them; bindings and users are unchanged.
- `docs/repository-setup/github.md` — describes `mcp-coder rebase` behaviour (base
  detection, base-on-origin guard); unchanged.
- `src/mcp_coder/cli/command_catalog.py` — the `rebase` / `fix-conflict` help
  descriptions stay correct; the exit-code text is the parser epilog (step 4).
- `tests/utils/test_toolkit_config.py`, `tests/cli/commands/test_verify_toolkit_rows.py`
  — name binding entries (`rebase`, `rebase_automated`), not modules.
