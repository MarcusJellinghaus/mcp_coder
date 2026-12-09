# Step 1 — Move the pure assessment layers into `assessment_layers.py`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), plus
> `.claude/knowledge_base/refactoring_principles.md`. Implement this step as a pure
> move: move code unchanged, edit only imports, the two module docstrings and the one
> docs line listed below. Run all checks listed under "Checks" and produce exactly one
> commit.

## WHERE

- New: `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`
- Source: `src/mcp_coder/workflows/vscodeclaude/assessment.py`
- Consumers: `src/mcp_coder/workflows/vscodeclaude/__init__.py`,
  `src/mcp_coder/workflows/vscodeclaude/cleanup.py`,
  `src/mcp_coder/hub/core/assess/next_action.py`
- Tests (imports only): `tests/workflows/vscodeclaude/conftest.py`,
  `test_assessment_layers.py`, `test_cleanup.py`, `test_detection.py`,
  `test_assessment_hold.py`, `test_assessment_unknown.py`,
  `test_assessment_orchestration.py`, `test_assessment_issue_facts.py`
- Docs: `docs/hub/architecture.md` (line with "pure, like `vscodeclaude/assessment.py`")

## WHAT — symbols moved (signatures unchanged)

```python
@dataclass(frozen=True)
class IssueFacts: ...
UNKNOWN_FACTS_REASON: str
def assess_liveness(signals: DetectionSignals) -> LivenessVerdict
def assess_issue_state(issue_facts: IssueFacts) -> IssueState
def assess_transition(prior_last_active: bool | None, verdict: LivenessVerdict) -> Transition
def _ineligibility_reasons(issue_state: IssueState) -> str
NO_WINDOW_REASON: str
CONFIRMING_REASON: str
def guard_reason(verdict: LivenessVerdict, transition: Transition, action: SessionAction) -> str | None
def decide(verdict, issue_state, transition, git_status: str, directory_empty: bool) -> Decision
def _decide_unguarded(verdict, issue_state, transition, git_status: str, directory_empty: bool) -> Decision
def would_delete(assessment: SessionAssessment) -> bool
def assess_session(folder, signals, issue_facts, git_status, directory_empty,
                   prior_last_active, dirty_reason=None) -> SessionAssessment
```

Stays in `assessment.py`: `logger`, `_UNKNOWN_FACTS`, `_github_username`,
`build_assessments`, `_log_assessment`, `build_active_session_set`, `render_explain`,
`apply_assessments`, `_fetch_issue_individually`, `_issue_facts`.

## HOW

### 0. Baseline
Collect the test count before any edit:
`run_pytest_check(extra_args=["--collect-only", "-q", "-o", "addopts=", "tests/workflows/vscodeclaude"])`.
Note the number.

### 1. Move
Try once:
`mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/workflows/vscodeclaude/assessment.py", symbol_names=[the 13 names above], dest_file="src/mcp_coder/workflows/vscodeclaude/assessment_layers.py", dry_run=True, timeout_seconds=300)`.
If the dry run succeeds, apply it and then do the fix-up in 2. If it times out or
errors, move by hand: cut every top-level statement from `class IssueFacts` through
the end of `assess_session` **except** the `_UNKNOWN_FACTS = IssueFacts(...)` block,
paste them unchanged and in the same order into the new file.

### 2. Imports and fix-up
`assessment_layers.py` header (relative imports, no logger):

```python
"""Assessment layers for vscodeclaude session state.

<the "This module is the ``assess`` stage ..." paragraph, verbatim>
"""

from dataclasses import dataclass

from ...workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY
from .types import (
    Decision,
    DetectionSignals,
    DirtyReason,
    IssueState,
    LivenessRule,
    LivenessVerdict,
    SessionAction,
    SessionAssessment,
    Transition,
)
```

If `move_symbol` was used: delete any `from .assessment import ...` line (absolute
form too) and any `logger` import or `logger = ...` definition it wrote into
`assessment_layers.py` (epic #1629, "Cross-cutting: `move_symbol` output needs a
fix-up"). After that cleanup the header must match the block above exactly.

`assessment.py`:
- Docstring: new summary line `IO side of the vscodeclaude session assessment.`, then
  the "The IssueFacts producer ..." paragraph, verbatim. The "pure layers" paragraph
  is removed (it moved).
- Add `from .assessment_layers import IssueFacts, assess_session`.
- If `move_symbol` was used: turn module-qualified names (`assessment_layers.IssueFacts(...)`,
  `assessment_layers.assess_session(...)`, type hints) back into plain names, and drop
  any absolute `import ...assessment_layers` line.
- Remove imports that are now unused: `run_ruff_fix(select=["F401"], target_directories=["src/mcp_coder/workflows/vscodeclaude"])`.
  Expected removals: `dataclass`, `BLOCKED_BY_DEPENDENCY` (keep `has_open_blocker`),
  `Decision`, `DirtyReason`, `IssueState`, `LivenessRule`, `LivenessVerdict`,
  `SessionAction`, `Transition`.

Consumers:
- `cleanup.py`: `from .assessment import guard_reason` → `from .assessment_layers import guard_reason`.
- `next_action.py`: `...vscodeclaude.assessment import would_delete` → `...vscodeclaude.assessment_layers import would_delete`.
- `__init__.py`: keep the comment `# Assessment (pure layers + orchestration)`; split
  the block into
  `from .assessment import (apply_assessments, build_active_session_set, build_assessments, render_explain)`
  and `from .assessment_layers import (IssueFacts, assess_issue_state, assess_liveness, assess_session, assess_transition, decide)`.

Tests — change import lines only:

| File | `assessment` keeps | `assessment_layers` gets |
|------|--------------------|--------------------------|
| `conftest.py` | — | `IssueFacts, assess_issue_state, assess_session` |
| `test_assessment_layers.py` | — | all 10 names |
| `test_cleanup.py` | — | `CONFIRMING_REASON, decide` |
| `test_detection.py` | — | `assess_liveness` |
| `test_assessment_hold.py` | `_issue_facts` | `CONFIRMING_REASON, assess_issue_state, decide` |
| `test_assessment_unknown.py` | `build_assessments` | `UNKNOWN_FACTS_REASON, decide` |
| `test_assessment_orchestration.py` | `apply_assessments, build_assessments` | `assess_session` |
| `test_assessment_issue_facts.py` | `_issue_facts as _produce_issue_facts` | `IssueFacts, assess_issue_state, decide` |

If `move_symbol` was used, also turn any module-qualified names it wrote into the test
files back into plain imports matching this table.

No patch string changes: every `mcp_coder.workflows.vscodeclaude.assessment.<name>`
target names a symbol that stays in `assessment.py`.

### 3. Docs
`docs/hub/architecture.md`: in the line "pure, like `vscodeclaude/assessment.py`",
replace the path with `vscodeclaude/assessment_layers.py`. Nothing else.

## ALGORITHM

```
collect baseline test count
move 13 symbols (tool, else hand) -> assessment_layers.py, order unchanged
write headers/docstrings; assessment.py imports IssueFacts, assess_session
ruff F401 fix; re-point consumer + test imports per table
edit one docs line
format, run checks, compare test count, review compact diff, commit
```

## DATA

No data structures or return values change. Public API of the package
(`mcp_coder.workflows.vscodeclaude.__all__`-level names) is identical.

## Checks

1. `run_format_code`.
2. In parallel: `run_mypy_check`, `run_ruff_check`, `run_pylint_check`,
   `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.
3. `run_pytest_check` with the unit-filter markers from CLAUDE.md on
   `tests/workflows/vscodeclaude` and `tests/hub`, then the full unit suite once.
4. Re-run the collect-only count: must equal the baseline.
5. `check_file_size(max_lines=650)`: both `assessment.py` and `assessment_layers.py`
   must be listed as passing (not over the limit).
6. `git diff` (compact): only moved code, imports, the two docstrings and the docs line.
   `assessment_layers.py` has no `logger` and no import from `.assessment`.

If a check cannot pass without changing code inside a moved symbol, write one line to
`pr_info/.blocked.txt` and stop.

## Commit

`git_commit(paths=[...all files above...], message="refactor(vscodeclaude): split pure assessment layers into assessment_layers.py")`.
