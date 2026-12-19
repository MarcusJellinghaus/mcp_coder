# Step 3 — Hub: flag on `RepoRef`, pickup warning leaves flag-off issues out

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

The hub's "waiting for the bot" warning (`LaunchBotCycle._track_pickup`) does not count an
issue at `status-11:issue-analysis-bot` in a repo whose `issue_conversation` is off: the
coordinator skips it on purpose (step 2). Such an issue still counts as pending bot work
(`bot_work_pending`) — accepted, unchanged.

## WHERE

- `src/mcp_coder/hub/core/repos.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- Tests: `tests/hub/core/test_repos.py`, `tests/hub/core/cycles/test_launch_bot_warning.py`
  (builders in `tests/hub/builders.py` may need the new field passed through, if they spell
  out every `RepoRef` field)

## WHAT

```python
# repos.py
_REPO_KEYS = (..., "issue_conversation")

@dataclass(frozen=True)
class RepoRef:
    ...
    local_path: Path | None = None
    issue_conversation: bool = False   # last, with default: existing constructors keep working

# _load_ref
issue_conversation=values[(section, "issue_conversation")] is True,
```

`launch_bot.py`, in `_track_pickup`: issues keyed `(owner/repo, number)`; the flag is per
config section name, so map through the registry.

## ALGORITHM

```
off = {ref.full_name.casefold()
       for name in ctx.repos
       if (ref := ctx.registry.by_name(name)) is not None and not ref.issue_conversation}
label = DISPATCH_OF_STEP["analyse-issue"]
pickup = [... existing filter ...
          and not (key[0].casefold() in off and label in issue["labels"])]
```

## HOW

- Import `DISPATCH_OF_STEP` from `mcp_coder.config.workflow_mapping` (already imports
  `WORKFLOW_MAPPING` from there).
- Extend the `_track_pickup` docstring: an issue at the analyse-issue label in a repo with
  `issue_conversation` off is skipped on purpose and never waits.

## Tests (write first)

- `test_repos.py`: `load_registry` reads `issue_conversation = true` as True; missing → False.
- `test_launch_bot_warning.py`, next to `test_issue_skipped_on_purpose_never_counts_as_waiting`:
  a `status-11` issue in a repo with the flag off never raises the waiting warning after
  > 10 minutes with idle executors; the same issue with the flag on does. `make_registry(*names)`
  only takes names, so for the "on" case build the registry with
  `RepoRegistry(refs=(replace(make_repo_ref("a"), issue_conversation=True),))`
  (`dataclasses.replace`; `make_repo_ref` from `tests/hub/builders.py`).

## DATA

`RepoRef.issue_conversation: bool` (default False).
