# Step 3: `create_plan` separates "not found" from "GitHub read failed"

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3 only, test
> first. Keep the change minimal and leave the project's checks passing.

## WHERE

- `src/mcp_coder/workflows/create_plan/prerequisites.py`
- `src/mcp_coder/workflows/create_plan/steps.py`
- `docs/processes-prompts/processes/02-plan-creation.md`, `docs/processes-prompts/claude_cheat_sheet.md`
- `tests/workflows/create_plan/`: `test_prerequisites.py`, `test_prerequisites_trust.py`,
  `test_phase_lines.py`, `test_steps.py`, `test_failure_handling.py`

## WHAT

```python
class IssueReadError(Exception):
    """The issue could not be read from GitHub."""

def check_prerequisites(project_dir: Path, issue_number: int) -> tuple[bool, IssueData]
def require_issue(run: RunContext) -> IssueData
```

## HOW

- Define `IssueReadError` next to `BaseBranchMissingError`; import it in `steps.py` the same way.
- Add it to the `Raises:` section of `check_prerequisites` and update the `require_issue` one.
- Leave the body-trust block and the not-found abort (stage and message) as they are.

## ALGORITHM

```
# check_prerequisites
try: issue_manager = IssueManager(project_dir); issue_data = issue_manager.find_issue(n)
except Exception as e: raise IssueReadError(f"Could not read issue #{n} from GitHub: {e}") from e
if issue_data is None: log "Issue #n not found"; return (False, create_empty_issue_data())

# require_issue
except IssueReadError as e:
    logger.error("%s", e)
    raise WorkflowAbort("prereq", "Prerequisites (GitHub read failed)", str(e)) from e
```

## DATA

`(True, issue)` on success, `(False, empty IssueData)` only for a missing issue,
`IssueReadError` for a failed read.

## Docs

Add "GitHub could not be read" to the causes in the `status-03f-prereq` row of both files.

## TESTS

- Switch the `get_issue` mocks in `test_prerequisites.py`, `test_prerequisites_trust.py` and
  `test_phase_lines.py` to `find_issue`.
- `test_prerequisites.py`: `None` returns `(False, empty)`; a 502, a connection error and a
  failing `IssueManager()` raise `IssueReadError`.
- `test_steps.py`: add an abort-table case for `IssueReadError`.
- `test_failure_handling.py`: one workflow test with `prerequisites.IssueManager` patched and
  `find_issue` raising a 502. Assert the `WorkflowFailure` passed to `handle_workflow_failure`:
  category `planning_prereq_failed`, stage "Prerequisites (GitHub read failed)", message holds
  the error and no "not found". Banner and failure comment are both built from this object.
- Slow or integration tests: none.
