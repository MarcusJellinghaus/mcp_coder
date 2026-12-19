# Step 2 — Busy label per mode, `ANALYSE_ISSUE_AUTO` and `--auto-approve`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

After this step `analyse-issue --auto-approve` runs the normal analysis under its own busy label `11ai` and still
ends at `11q`. The approval comes in step 5.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/definition.py`
- `src/mcp_coder/workflows/analyse_issue/steps.py` (`claim_issue`)
- `src/mcp_coder/workflows/analyse_issue/finish.py` (`write_body`, `finish`)
- `src/mcp_coder/workflows/analyse_issue/core.py` (`run_analyse_issue_workflow`)
- `src/mcp_coder/cli/commands/analyse_issue.py`
- Tests: `test_definition.py`, `test_steps.py` (adapt the calls only, no new tests: the file is at 747 lines),
  `test_finish.py`, `test_core.py`, `tests/cli/commands/test_analyse_issue.py`

## WHAT

```python
# definition.py
def busy_label_name(label_id: str) -> str: ...          # id_to_name[label_id]
def still_busy(run: RunContext) -> bool: ...            # uses busy_label_name(run.definition.busy_label_id)
ANALYSE_ISSUE_AUTO = dataclasses.replace(ANALYSE_ISSUE, busy_label_id=BUSY_AUTO_LABEL_ID)

# steps.py
def claim_issue(project_dir: Path, issue_number: int, busy_label_id: str) -> IssueData | None: ...
    # to_label_id=busy_label_id instead of BUSY_LABEL_ID

# finish.py
write_body(...)   # CLOSED_OR_MOVED check: busy_label_name(run.definition.busy_label_id)
finish(run)       # apply_final_label(run.project_dir, run.definition.busy_label_id, SUCCESS_LABEL_ID, ...)

# core.py
def run_analyse_issue_workflow(issue_number, project_dir, provider, mcp_config=None,
                               settings_file=None, auto_approve: bool = False) -> int: ...

# cli/commands/analyse_issue.py
parser.add_argument("--auto-approve", action="store_true",
    help="Approve the issue (status-02, or status-01b if blocked) when no open questions remain")
run_analyse_issue_workflow(..., auto_approve=args.auto_approve)
```

## ALGORITHM (`run_analyse_issue_workflow`)

```
definition = ANALYSE_ISSUE_AUTO if auto_approve else ANALYSE_ISSUE
start = claim_issue(project_dir, issue_number, definition.busy_label_id)
if start is None: return 1
run = RunContext(..., definition=definition)
return run_workflow(run, partial(analyse_issue, start=start))
```

Remove the now-unused `BUSY_LABEL_ID` imports from `steps.py` and `finish.py`.

## Tests first

- `test_definition.py`:
  - `busy_label_name(BUSY_AUTO_LABEL_ID)` returns the `11ai` name.
  - `still_busy` with an `ANALYSE_ISSUE_AUTO` run: True at `11ai`, False at `11i`.
  - `ANALYSE_ISSUE_AUTO` differs from `ANALYSE_ISSUE` only in `busy_label_id`.
- `test_finish.py`:
  - `write_body` with an auto run treats an issue at `11i` as moved and one at `11ai` as busy.
  - `finish` passes the definition's busy label ID.
- `test_core.py`:
  - The claim is called with `"issue_analysing"` by default and with `"issue_analysing_auto"` and
    `ANALYSE_ISSUE_AUTO` when `auto_approve=True`.
  - The abort test variant for auto mode reports `from_label_id == "issue_analysing_auto"`.
- `test_analyse_issue.py`:
  - The option parses, and the default is False.
  - The handler passes `auto_approve`; existing `Namespace` objects get `auto_approve=False`.

## DATA

`ANALYSE_ISSUE_AUTO: WorkflowDefinition`; there are no new return types.
