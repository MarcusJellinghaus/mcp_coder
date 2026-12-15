# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_1.md:9` — high — The hard precondition "#1890 must be merged, else write `.blocked.txt` and stop" blocks the whole plan today: #1890 is open (`status-06:implementing`), `workflows/rebase_automated.py` still exists, and `workflow_steps/rebase.py` is still a module. Neither #1888 nor #1890 makes #1890 a blocker ("whichever lands second rebases"). Step 1 is a pure rename that works with today's import paths, and the only import #1890 changes is one line in `after_steps.py`. Drop the gate, or make it a note: "if #1890 is merged, use its paths".
`pr_info/steps/step_4.md:5` — high — Step 4 is too large for one commit and one context. It writes about 20 step wrappers, rewrites a 737-line `core.py` into 4 functions, removes `_fail`, adds the import contract, and moves patch targets in about 12 test files (about 150 tests). Split it into two steps that each leave a working state. 4a: run under `run_workflow` with `review_definition`, replace each `return _fail(...)` with `raise review_abort(...)` inside the existing `body`, move the `handle_workflow_failure` patch to `failure_handling`, update the formatter pre-flight and crash-path tests, delete `_fail` and `test_handoff_fail.py` (the `noqa` comments stay). 4b: add `steps.py`, `RoundState` and the split script, move the `core.*` patch targets to `steps.*`, add the import contract, remove both `noqa: C901`.
`pr_info/steps/step_4.md:137` — medium — Moving the `round_applied` patch to `steps` patches the new step wrapper `steps.round_applied(run, sha_before)`. The patch only takes effect if `core.py` looks it up through the module (`steps.round_applied`). The listed imports (`.steps` steps) suggest `from .steps import round_applied`, and then the patch misses: the real `git_diff` runs on `tmp_path` and returns "applied", so the no-op tests in `test_core.py`, `test_core_round_outcomes.py` and `test_round_applied.py` fail. Patch `after_steps.round_applied` instead (the wrapper reads it through the module), or tell `core.py` to call the steps through the module.
`pr_info/steps/step_4.md:140` — low — `test_core_formatter_preflight.py:26` also does `monkeypatch.setattr(core, "run_formatters", ...)`. That attribute no longer exists in `core` after step 4, so the test raises `AttributeError`. The step lists only the `_fail` / `check_formatter_config` change for this file; add the `core.run_formatters` → `steps.run_formatters` retarget.
`pr_info/steps/step_4.md:150` — low — No review test asserts that `failure_comment` nests inside `review_round`: `handle_workflow_failure` is always mocked, and `failure_comment` appears in no file under `tests/workflows/review/`. Remove this instruction so the implementer does not search for tests that don't exist.
`pr_info/steps/summary.md:77` — low — Deviation 3 (`RoundState` in `steps.py`) is listed as a behaviour deviation but is a layout choice. The cycle it avoids can be broken the way `refactoring_principles.md` prescribes: steps only read the state, so a `TYPE_CHECKING` import of `RoundState` from `core` is enough, which is where #1888 put it. Either keep it in `core.py` with a type-only import, or move this item out of "Behaviour deviations".

**Decisions**:

tasks

- pr_info/steps/step_1.md:9 — Remove the hard precondition that #1890 must be merged (and the instruction to write `.blocked.txt` and stop). Replace it with a note: 'If #1890 has been merged, use its new import paths (e.g. the rebase import in `after_steps.py`); otherwise use the current paths. Whichever lands second rebases.'
- pr_info/steps/step_4.md — Split step 4 into two steps, each of which leaves the code in a working, test-passing state. Step 4a: run under `run_workflow` with `review_definition`; inside the existing `body`, replace each `return _fail(...)` with `raise review_abort(...)`; move the `handle_workflow_failure` patch target to `failure_handling`; update the formatter pre-flight and crash-path tests; delete `_fail` and `test_handoff_fail.py`; keep the `noqa: C901` comments. Step 4b: add `steps.py` and the split script; move the `core.*` patch targets to `steps.*`; add the import contract; remove both `noqa: C901`. Renumber the later steps and update the references in summary.md.
- pr_info/steps/step_4.md:137 — Fix the `round_applied` patch target. Tell the implementer to patch `after_steps.round_applied`, which the `steps.round_applied` wrapper looks up through its module, rather than `steps.round_applied`. A `from .steps import round_applied` in `core.py` would make that patch miss, and the no-op tests in `test_core.py`, `test_core_round_outcomes.py` and `test_round_applied.py` would fail.
- pr_info/steps/step_4.md:140 — Add the retarget of `monkeypatch.setattr(core, "run_formatters", ...)` to `steps.run_formatters` in `test_core_formatter_preflight.py:26` to the list of test-file changes.
- pr_info/steps/step_4.md:150 — Remove the instruction about tests that assert `failure_comment` nests inside `review_round`. No such tests exist under `tests/workflows/review/`.
- pr_info/steps/summary.md:77 and the step that adds `steps.py` — Keep `RoundState` in `core.py`, as #1888 specifies. In `steps.py`, import it only for type checking (`if TYPE_CHECKING: from .core import RoundState`), as `refactoring_principles.md` prescribes. Remove deviation 3 from 'Behaviour deviations' in summary.md.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_5.md:158` — low — Step 5 says only the `core._resolve_context` patch in `test_gates.py::TestGateWiredIntoCore` stays valid. It misses the second `core` patch in that test: `monkeypatch.setattr(core, "check_open_tasks_gate", ...)` at `tests/workflows/review/test_gates.py:145-148`. After step 5, `core.py` no longer imports `check_open_tasks_gate`, so `monkeypatch.setattr` raises `AttributeError` and the test fails. Add the retarget to `steps.check_open_tasks_gate` to the step's test changes.
`pr_info/steps/summary.md:50` — low — "No new per-step unit tests" leaves the new `review/steps.py` without a `tests/workflows/review/test_steps.py`, because step 1 renames the existing `test_steps.py` to `test_after_steps.py`. That departs from the conversion recipe (`docs/architecture/workflows.md:92`: steps are tested in `test_steps.py` with their helpers patched where `steps.py` imports them) and from the planning principle that tests mirror the source. Either name this as a deliberate deviation in the summary, or add a small `test_steps.py` for the step wrappers that only abort (`require_formatter_config`, `require_no_open_tasks`, `abort_round`, `fail_open_ci_finding`).

**Decisions**:

tasks

- pr_info/steps/step_5.md:158 — In the test changes for `test_gates.py::TestGateWiredIntoCore`, add a retarget of `monkeypatch.setattr(core, "check_open_tasks_gate", ...)` at `tests/workflows/review/test_gates.py:145-148` to `steps.check_open_tasks_gate`. Only the `core._resolve_context` patch stays on `core`.
- pr_info/steps/summary.md:50 and the step that adds `review/steps.py` — Replace 'No new per-step unit tests' with a new `tests/workflows/review/test_steps.py`, following `docs/architecture/workflows.md:92`. Cover the step wrappers that only abort (`require_formatter_config`, `require_no_open_tasks`, `abort_round`, `fail_open_ci_finding`), patching their helpers where `steps.py` imports them, and assert the abort each one raises.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
