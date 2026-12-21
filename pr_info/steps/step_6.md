# Step 6 — Real-git round-trip test (`git_integration`)

See [summary.md](./summary.md), section "New module" (`_baseline`).
Acceptance: "After a successful baseline HEAD is back at the rebased state;
after a failed one the branch is at `pre_sha`; tested against a real git repo".

## WHERE

- New `tests/workflow_steps/rebase/test_check_loop_real_git.py`, marked
  `pytestmark = pytest.mark.git_integration`.

## WHAT

A fixture `real_rebase(bare_remote, monkeypatch)` that stubs everything except
git:

- `rebase_module._preflight` → `None`;
- `rebase_module._resolve_base_branch` → `("main", None)`;
- `rebase_module.prepare_llm_environment` → `{}`;
- `rebase_module.get_binding` → `("test@quick",)`;
- `check_loop._run_check` → a stub that records
  `bare_remote.local.head.commit.hexsha` on every call.

`_prompt_in_session` is patched to fail the test if called (no fix turn is
expected).

## ALGORITHM

```
base: bare_remote.move_base("base2"); bare_remote.commit_local("local1"); pre_sha = local HEAD
case 1 (pre-existing failure): stub returns {"test: t::x"} on every call
    → run_llm_rebase(...) == "ok"; heads seen = [rebased, pre_sha]; local HEAD == remote_sha() == rebased
case 2 (baseline cannot run): call 1 returns {"test: t::x"}, call 2 raises CheckRunError
    → reason "rebase_failed", needs_human; local HEAD == pre_sha; remote_sha() unchanged
```

`rebased` is the HEAD seen on the first check call; assert that it differs
from `pre_sha`.

## DATA

Assertions compare tuples, so a failure shows the reason and the SHAs
together, as in `test_engine_branch_moved.py`.

## Tests

The test is the deliverable. If `bare_remote` (in `tests/conftest.py`) lacks
`move_base` or `commit_local`, write one line to `pr_info/.blocked.txt` and
stop.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement
> step 6 only. Create
> `tests/workflow_steps/rebase/test_check_loop_real_git.py` with the
> `git_integration` marker and the two cases described, using the
> `bare_remote` fixture. Run this file with the `git_integration` marker,
> plus the project's checks; all must pass. Make exactly one commit.
