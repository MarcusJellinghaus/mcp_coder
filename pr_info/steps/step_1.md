# Step 1: move the linked-issue tests to their own file

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1 only.
> This is a pure test refactoring: no production code and no test behaviour changes.

## WHERE

All in `tests/workflows/analyse_issue/`:

- `_helpers.py` (new)
- `conftest.py` (new)
- `test_linked_issues.py` (new)
- `test_steps.py` (modified)

Reason: `test_steps.py` is almost at the file-size limit and step 2 adds tests.

## WHAT

| File | Content moved from `test_steps.py`, unchanged |
|---|---|
| `_helpers.py` | `ISSUE_NUMBER`, `FULL_NAME`, `SECRET`, `LABELS`, `_name(label_id: str) -> str`, `_issue(**overrides: Any) -> IssueData` |
| `conftest.py` | fixtures `run`, `manager`, `trust`, `trusted` (stays `autouse=True`) |
| `test_linked_issues.py` | `_ref(repo, number)`, `_linked_reader(issues)`, `class TestReadLinkedIssues` |

Everything else stays in `test_steps.py`, including `label_update` and `_rate_limit`.

## HOW

- Both test files import with `from ._helpers import ...` (the folder has `__init__.py`).
- Fixtures are picked up from `conftest.py`; never import from it.
- `trusted` may apply to the whole folder: it only patches `steps.get_trusted_commenters`,
  and no other test there needs the real one.
- Give each new file a module docstring; remove unused imports from `test_steps.py`.
- Do not add an entry to `.large-files-allowlist`.

## ALGORITHM

None.

## DATA

Unchanged.

## TESTS

- `tests/workflows/analyse_issue/` (the whole folder, since `conftest.py` affects all of it).
  The number of tests is the same as before the move.
- Slow or integration tests: none.
