# Step 8: Jenkins watcher treats an open native blocker like an ignore label

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`). Implement step 8 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and `check_file_size` (`tools/jenkins_watch.py` is 731 lines, limit 750).
> Fix until all pass. Produce exactly one commit.

## WHERE

- `tools/jenkins_watch_labels.py` (`IssueRead`, `read_issues`, new `ignored_names`)
- `tools/jenkins_watch.py` (import, `check_labels`, module docstring wording)
- `tests/tools/test_jenkins_watch_labels.py`
- `tests/tools/test_jenkins_watch_labels_github.py`
- `tests/tools/test_jenkins_watch_github.py`

## WHAT

```python
DEPENDENCY_BLOCKED = "blocked by dependency"  # pseudo-name added to an issue's ignore labels

@dataclass(frozen=True)
class IssueRead:
    names: list[str]
    closed: bool
    updated_at: datetime | None
    dependency_blocked: bool = False  # an open native "blocked by" issue

def ignored_names(labels: Labels, read: IssueRead | None) -> list[str]:
    """Return the issue's ignore labels, plus DEPENDENCY_BLOCKED for an open native blocker."""
```

## HOW

- No `mcp_coder.workflow_utils` import: the watcher runs on the tool env's mcp-coder and is
  copied verbatim to mcp-workspace; an older tool env would crash on the import. The rule is
  inlined.
- The new `IssueRead` field goes last, with a default: tests build `IssueRead` positionally.
- `read_issues` passes `(raw.get("blocked_by_open") or 0) > 0` as the 4th argument. `.get()`
  keeps cache entries from older tool envs working.
- `jenkins_watch.py`:
  - import `ignored_names` instead of `ignore_labels` (no other use of `ignore_labels` there);
  - in `check_labels` replace
    `ignored = ignore_labels(labels, read.names) if read else []`
    with `ignored = ignored_names(labels, read)`;
  - module docstring: the label rule reads "closed -> done; ignore label or open native blocker
    -> your-turn;". Re-wrap within the paragraph; net growth at most one line.
- Everything keyed on `ignored` follows unchanged: `check_labels`' early returns, `decide()`'s
  `your-turn` detail, `next_commands` (no `next:` line), PR verdicts, and the `--issues` list mode.

## ALGORITHM

```
ignored_names:
    if read is None: return []
    names = ignore_labels(labels, read.names)
    return names + [DEPENDENCY_BLOCKED] if read.dependency_blocked else names
```

## DATA

`decide()` for a natively blocked issue returns
`("your-turn", "<status> (blocked by dependency)")`, e.g. the line
`RESULT: your-turn status-02:awaiting-planning (blocked by dependency)`.

## TESTS (written first)

The watcher reads raw cache entries, not `IssueData`; these tests build entries with the
existing `_issue(**fields)` helper in `test_jenkins_watch_labels_github.py`.

`test_jenkins_watch_labels_github.py`:
1. Parametrized `fields` → expected flag: `{}` → False, `{"blocked_by_open": None}` → False,
   `{"blocked_by_open": 0}` → False, `{"blocked_by_open": 2}` → True. Set
   `fake_cache["issues"] = [_issue(**fields)]`; `_read_issues([43])[43].dependency_blocked`
   equals the flag.
2. Existing equality assertions with three positional `IssueRead` args still pass (default
   field).

`test_jenkins_watch_labels.py`:
3. `ignored_names(LABELS, None) == []`.
4. Label only, native only, both, neither: `IssueRead(["status-02:awaiting-planning",
   *extra], False, None, dependency_blocked=flag)` → `["blocked"]`,
   `["blocked by dependency"]`, `["blocked", "blocked by dependency"]`, `[]`.

`test_jenkins_watch_github.py` (the `issue()` helper builds `IssueRead`; give it a
`dependency_blocked: bool = False` keyword):
5. A bot-pickup read (`issue("status-02:awaiting-planning", dependency_blocked=True)`) after a
   build ends on `status-02:awaiting-planning`: the run returns `your-turn` (not `stuck` after
   10 min) and the last line ends with
   `RESULT: your-turn status-02:awaiting-planning (blocked by dependency)`. Follow
   `test_github_read_after_a_build_decides` for the setup.

## Commit message

`feat(jenkins_watch): report your-turn for issues with open native blockers`
