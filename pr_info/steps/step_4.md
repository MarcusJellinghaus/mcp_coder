# Step 4 — LLM rebase engine as named steps (C901 ≤ 15)

> **LLM prompt:** Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_4.md`) only. Behaviour-preserving restructure of
> `workflow_steps/rebase/engine.py`: same calls in the same order, same log lines,
> same outcomes. Existing tests are the safety net and should pass unchanged. One
> commit.

## Goal

`run_llm_rebase` and every new function at C901 ≤ 15; remove the
`# noqa: C901  # complexity baseline, #1890` comment.

## WHERE

- `src/mcp_coder/workflow_steps/rebase/engine.py`
- `docs/architecture/workflows.md`
- `docs/architecture/architecture.md`, `docs/architecture/logging.md` (only if they
  name the engine's functions)

## WHAT

Private state object (replaces the `run_checks` closure and `partial(_end)`):

```python
@dataclass
class _Run:
    project_dir: Path
    provider: str
    mcp_config: str | None
    settings_file: str | None
    automated: bool
    stage_level: int                       # INFO when automated, else OUTPUT
    base: str = ""
    pre_sha: str = ""
    checks_seconds: float = 0.0
    session_id: str | None = None
    env_vars: dict[str, str] = field(default_factory=dict)
    conflict_counts: Counter[str] = field(default_factory=Counter)
    stops: int = 0                         # LLM conflict stops (today's `stop`)
    resolved: set[str] = field(default_factory=set)
```

Named steps (module-level functions, so the `patched` fixture's monkeypatches on
engine-module names keep working):

```python
def _end(run: _Run, reason, text, *, needs_human=False, push_rejected=False, stats=None) -> RebaseOutcome
def _run_checks(run: _Run) -> tuple[set[FailureKey], FixTexts]      # adds wall time to run.checks_seconds
def _prompt(run: _Run, prompt: str, step_name: str, bash_grants: Sequence[str] | None = None) -> None
def _guards(run: _Run, base_branch: str | None) -> RebaseOutcome | None   # preflight, base, fetch, on-origin, pr_info; sets run.base
def _check_needed(run: _Run) -> RebaseOutcome | None                      # needs_rebase: no-op (ok) or error
def _check_start(run: _Run) -> RebaseOutcome | None                       # pre_sha + first branch check; sets run.pre_sha
def _baseline(run: _Run) -> set[FailureKey] | RebaseOutcome
def _rebase(run: _Run) -> RebaseOutcome | None                            # rebase_start, loop, "Conflicts resolved" line
def _resolve_stop(run: _Run, result: RebaseResult) -> RebaseResult | RebaseOutcome  # one conflict stop
def _resolve_with_llm(run: _Run, files: list[str]) -> RebaseOutcome | None          # prompt + one marker retry
def _fix_regressions(run: _Run, baseline: set[FailureKey]) -> tuple[int, RebaseOutcome | None]
def _fix_turn(run: _Run, regressions: set[FailureKey], fix_texts: FixTexts, attempt: int, perms: list[str], text: str) -> None
def _finish(run: _Run, regressions_found: int) -> RebaseOutcome          # corroborate, 2nd branch check, push
def run_llm_rebase(...) -> RebaseOutcome                                  # signature unchanged
```

Keep the existing helpers and their signatures (`_is_clean`,
`_rebase_in_progress_or_none`, `_abort_rebase`, `_restore_note`,
`_rebase_success_shape`, `_stage_all_and_continue`, `_MARKER_RETRY_PROMPT`,
`_MAX_SAME_FILE_CONFLICTS`, `_MAX_FIX_ATTEMPTS` with their "/rebase abort rule"
comments) — tests call or patch them.

## ALGORITHM

Orchestrator:
```
run = _Run(...); logger.log(run.stage_level, "Starting automated rebase...")
stopped = _guards(run, base_branch) or _check_needed(run) or _check_start(run)
if stopped: return stopped
baseline = _baseline(run); if isinstance(baseline, RebaseOutcome): return baseline
try: run.env_vars = prepare_llm_environment(project_dir)
     stopped = _rebase(run); if stopped: return stopped
     found, stopped = _fix_regressions(run, baseline); return stopped or _finish(run, found)
except CheckRunError / Exception: unchanged bodies, via _end(run, …)
finally: if _rebase_in_progress_or_none(project_dir): _abort_rebase(project_dir)
```

`_rebase` / `_resolve_stop` (one stop = today's loop body, same order):
```
error status -> end; blob info fails -> end; no files -> skip if nothing staged else end
binary -> end; update counts; repeated -> end
pr_info files -> resolve_take_theirs_or_remove (fail -> end)
others -> log, run.stops += 1, _resolve_with_llm(run, others) (markers left -> end); run.resolved.update(others)
return _stage_all_and_continue(project_dir)
```

`_fix_regressions`: verify line, `_run_checks`, `regressions = keys - baseline`,
`found = len(regressions)`, loop with stall guard and attempt cap, lazily loading
`perms` on the first turn (`"rebase_automated" if run.automated else "rebase"`),
`_fix_turn` = log line + prompt + `run_formatters` + `commit_all_changes`; then
re-check; leftover regressions → restore + `_end(run, "rebase_failed", …, needs_human=True)`.

`_finish`: `_rebase_success_shape` fails → restore + needs-human end; second
`_check_branch_not_moved` → restore + `branch_moved` / `push_failed` end;
force-push with lease → ok with `LlmRebaseStats(len(run.resolved), found, run.checks_seconds)`;
rejection → ERROR line, restore, `push_failed` with `push_rejected=True`.

## HOW

- `_end`'s log behaviour from step 3 is unchanged; `automated` now comes from `run`.
- Today's early guards run before the `try`; keep them there (the `except` /
  `finally` net must not cover them, as today).
- `pre_sha` is set before the `try`, as today.

## Tests

No new behaviour, so no new test is required. If a split leaves a branch of a new
named step that no existing test reaches, add a focused test in
`tests/workflow_steps/rebase/test_workflow*.py` using `patched`.

## Docs

`docs/architecture/workflows.md`: drop "#1890 needs nothing from the runtime" under
"Later extensions"; in the Layers table / "Two step tiers", name
`workflow_steps/rebase/` as a technical helper package (the engine returns
`RebaseOutcome`, never raises `WorkflowAbort`), and `cli/commands/rebase.py` as a
script without the runtime that maps the outcome to exit codes.

## Done

No `noqa: C901` in `workflow_steps/rebase/`; every function there is at
C901 ≤ 15; all checks pass with the existing tests unchanged (or only extended).
