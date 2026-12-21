# Step 7 — Real-git round-trip test (`git_integration`)

See [summary.md](./summary.md), section "New module" (`_baseline`).
Acceptance: "After a successful baseline HEAD is back at the rebased state;
after a failed one the branch is at `pre_sha`; tested against a real git repo".

## WHERE

- `tests/workflow_steps/rebase/test_engine_branch_moved.py` — two new cases in
  the existing `TestRealGit` class (already marked `git_integration`). The
  tests call `run_llm_rebase`, so they stay with the engine's real-git tests.
  No new test file.

## WHAT

Reuse the existing `all_checks` fixture (after step 5 it stubs everything
except git: `_preflight`, `_resolve_base_branch`, `prepare_llm_environment`,
`rebase_module.get_binding` → `("test@quick",)`, and `check_loop._run_check`).
Each case sets `all_checks.side_effect` to a stub that records
`bare_remote.local.head.commit.hexsha` on every call.

Patch `rebase_module._prompt_in_session` in each case to fail the test if
called (no fix turn is expected).

## ALGORITHM

```
base: bare_remote.move_base("base2"); bare_remote.commit_local("local1"); pre_sha = local HEAD
case 1 (pre-existing failure): stub returns ({"test: t::x"}, "") on every call
    → run_llm_rebase(...) == "ok"; heads seen = [rebased, pre_sha]; local HEAD == remote_sha() == rebased
case 2 (baseline cannot run): call 1 returns ({"test: t::x"}, ""), call 2 raises CheckRunError
    → reason "rebase_failed", needs_human; local HEAD == pre_sha; remote_sha() unchanged
```

`rebased` is the HEAD seen on the first check call; assert that it differs
from `pre_sha`.

## DATA

Assertions compare tuples, so a failure shows the reason and the SHAs
together, as the existing `TestRealGit` cases do.

## Tests

The tests are the deliverable.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement
> step 7 only. Add the two cases described to the `TestRealGit` class in
> `tests/workflow_steps/rebase/test_engine_branch_moved.py`, reusing its
> `all_checks` fixture and the `bare_remote` fixture. Run this file with the
> `git_integration` marker, plus the project's checks; all must pass. Make
> exactly one commit.
