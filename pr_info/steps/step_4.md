# Step 4 — One result type and the thin `mcp-coder rebase` script

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_4.md`) only. Tests first, then the code. Behaviour (exit
> codes, console lines, `reason` texts) stays identical. One commit.

## Goal

`RebaseRunResult` goes; the engine returns `RebaseOutcome`. The exit-code mapping
lives only in `cli/commands/rebase.py`, which joins the `workflow_scripts` contract.

## WHERE

- `src/mcp_coder/workflow_steps/rebase/git_only.py` — `RebaseOutcome.needs_human`, docstrings
- `src/mcp_coder/workflow_steps/rebase/engine.py` — `_end`, rename
  `run_rebase_workflow` → `run_llm_rebase`, delete `RebaseRunResult`
- `src/mcp_coder/workflow_steps/rebase/fallback.py` — merge on `RebaseOutcome`
- `src/mcp_coder/workflow_steps/rebase/__init__.py` — export `run_llm_rebase`
- `src/mcp_coder/cli/commands/rebase.py` — `exit_code`, thin `execute_rebase`
- `src/mcp_coder/cli/workflow_parsers.py` — epilog
- `.importlinter` — `workflow_scripts`
- Tests: `tests/cli/commands/test_rebase.py`,
  `tests/workflow_steps/rebase/{test_engine*.py,test_marker_retry.py,test_fallback.py}`,
  `tests/rebase_fixtures.py`, `tests/workflows/fix_conflict/test_output_lines.py`,
  `tests/workflow_utils/test_phase_lines_shared.py`
- Docs: `docs/cli-reference.md`, `docs/architecture/logging.md` (only if they name
  `RebaseRunResult` / `run_rebase_workflow`)

## WHAT

`git_only.py`:

```python
@dataclass(frozen=True)
class RebaseOutcome:
    ...                        # existing fields unchanged
    needs_human: bool = False  # the LLM rebase stopped where a person must look
```

Docstring updates in `RebaseOutcome`:

- `llm_stats`: set by the LLM rebase on its push success; on the fallback's `ok`
  outcome, None means git-only.
- `llm_detail`: the LLM rebase engine always sets it (its end text); the git-only
  rebase leaves it None; the fallback adds the engine's text or why the LLM rebase
  was skipped. Replaces "None when it did not run".
- `ok`: also covers the engine's no-op `ok` (already current with the base), where
  nothing is pushed and `origin/<branch>` is not checked; the "origin/<branch> holds
  HEAD" guarantee applies to the git-only rebase and to the engine's push success.

`engine.py`:

```python
def _end(
    reason: RebaseReason,
    text: str,
    *,
    automated: bool = False,
    needs_human: bool = False,
    push_rejected: bool = False,   # logging only: "Aborted:" instead of ERROR
    stats: LlmRebaseStats | None = None,
) -> RebaseOutcome: ...

def run_llm_rebase(
    project_dir: Path,
    provider: str,
    base_branch: str | None = None,
    mcp_config: str | None = None,
    settings_file: str | None = None,
    automated: bool = False,
) -> RebaseOutcome: ...
```

`cli/commands/rebase.py`:

```python
def exit_code(outcome: RebaseOutcome) -> int:
    """Exit-code contract of ``mcp-coder rebase``: 0 ok, 1 needs human, 2 error."""
```

## ALGORITHM

`_end` (same log lines as today):
```
if reason != "ok" and automated: log OUTPUT "LLM rebase failed: %s"
elif needs_human or push_rejected: log OUTPUT "Aborted: %s"
elif reason != "ok": logger.error("%s", text)
else: log OUTPUT "%s"
return RebaseOutcome(reason, llm_detail=text, needs_human=needs_human, llm_stats=stats)
```

Engine call sites (mechanical):
- `end(0, t)` → `end("ok", t)`; push success keeps `stats=…`;
- `end(1, t)` → `end("rebase_failed", t, needs_human=True)`;
- `end(2, t)` (guards, needs_rebase error, HEAD unresolved, baseline failed to run)
  → `end("rebase_failed", t)`;
- `end(2, t, branch_check=bc)` → `end("branch_moved" if bc == "moved" else "push_failed", t)`;
- `end(2, t, push_rejected=True)` → `end("push_failed", t, push_rejected=True)`.
Keep `functools.partial(_end, automated=automated)` for now (step 5 replaces it).
`BranchCheck` import may become unused — drop it.

Fallback (after `result = run_llm_rebase(..., automated=True)`):
```
if result.reason in ("push_failed", "branch_moved"):
    return replace(outcome, reason=result.reason, files=(), llm_detail=result.llm_detail, branch_unchanged=False)
if not result.ok: return replace(outcome, llm_detail=result.llm_detail)
plain push unchanged (push_failed + fixed detail on rejection)
return replace(outcome, reason="ok", files=(), llm_detail=result.llm_detail,
               branch_unchanged=False, llm_stats=result.llm_stats or LlmRebaseStats(0, 0, 0.0))
```

CLI:
```
exit_code: 0 if outcome.ok else (1 if outcome.needs_human else 2)
execute_rebase: unchanged arg resolution; inside rebase_settings_file(project_dir, "rebase", explicit):
    return exit_code(run_llm_rebase(project_dir, provider, args.base_branch, mcp_config, settings_file))
```
Imports: `from ...workflow_steps.rebase import RebaseOutcome, rebase_settings_file, run_llm_rebase`.
Module docstring: the exit-code contract lives here (0 = success or no-op,
1 = aborted / needs human, 2 = error / push rejected / branch moved); drop the
`summary.md` reference. Also drop the `summary.md` references in `engine.py`
(point to `cli/commands/rebase.py`) and `permissions.py` (keep the rule, drop the
citation).

## HOW

- `.importlinter` `[importlinter:contract:workflow_scripts]` `source_modules`: add
  `mcp_coder.cli.commands.rebase`.
- `cli/workflow_parsers.py` rebase epilog: `2 = error (bad repo/args, push rejected, branch moved)`;
  update any test asserting the epilog text.
- `__init__.py`: export `run_llm_rebase` instead of `run_rebase_workflow`.

## Tests (write first)

- `tests/cli/commands/test_rebase.py`: rewrite on `RebaseOutcome`. It owns the
  exit-code mapping: an `exit_code` table (ok → 0; `rebase_failed`+`needs_human` → 1;
  `rebase_failed`, `push_failed`, `branch_moved` → 2); `execute_rebase` patches
  `mcp_coder.cli.commands.rebase.run_llm_rebase` and
  `mcp_coder.workflow_steps.rebase.permissions.llm_permissions`; keep the temp
  settings-file, explicit-settings, ValueError → 2 and boundary → 2 tests.
- Engine tests (`tests/workflow_steps/rebase/test_engine*.py`, `test_marker_retry.py`):
  `tests/rebase_fixtures.py` `_run` calls `run_llm_rebase` and returns `RebaseOutcome`.
  These tests do not import from `mcp_coder.cli`; they assert the outcome fields
  directly. Mechanical assertion changes:
  - `result.exit_code == 0` → `result.reason == "ok"`;
  - `result.exit_code == 1` → `result.reason == "rebase_failed" and result.needs_human`;
  - `result.exit_code == 2` → the specific reason with `needs_human` False:
    `"rebase_failed"` (guards, needs_rebase error, HEAD unresolved, baseline failed
    to run), `"push_failed"` (push rejected, branch-check error), `"branch_moved"`;
  - `result.reason` → `result.llm_detail`;
  - `result.push_rejected` → `result.reason == "push_failed"` (plus the logged
    "Aborted:" line where asserted);
  - `result.branch_check == "moved"` → `result.reason == "branch_moved"`,
    `"error"` → `"push_failed"`;
  - `result.stats` → `result.llm_stats`.
- Fallback tests (`test_fallback.py`): mocks return `RebaseOutcome` instead of
  `RebaseRunResult`; patch `…rebase.fallback.run_llm_rebase`; all expected outcomes
  unchanged.
- `tests/workflow_utils/test_phase_lines_shared.py` (`test_llm_crash_logs_one_ok_pair`):
  the patch of `mcp_coder.workflow_steps.rebase.fallback.run_rebase_workflow` (retargeted
  there in step 3) becomes `…fallback.run_llm_rebase`; side effect and assertions
  unchanged.
- Add one test: an engine `needs_human` failure through the fallback keeps the
  git-only reason / files / `branch_unchanged` and only adds `llm_detail`.

## DATA

`RebaseOutcome(reason, base_branch=None, base_sha=None, files=(), llm_detail=<text>,
branch_unchanged=False, llm_stats=<stats on push success>, needs_human=<exit-1 site>)`
from the engine; `int` 0 / 1 / 2 from `exit_code`.

## Done

`RebaseRunResult` and `run_rebase_workflow` are gone (grep `src/`, `tests/`, `docs/`);
the CLI imports no git / LLM module and the `workflow_scripts` contract holds for it;
no test under `tests/workflow_steps/` imports `mcp_coder.cli`; all checks pass.
