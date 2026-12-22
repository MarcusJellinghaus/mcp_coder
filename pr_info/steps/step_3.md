# Step 3 — Test first: `merge-pr` judges the mergeable state before the second review read

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`: add one test to `tests/cli/commands/test_gh_tool_merge_pr.py` that pins `refused: dirty` for a PR that is `dirty` and has an unresolved thread in the alert gate's feedback. Production code stays unchanged. One commit.

## WHERE

- `tests/cli/commands/test_gh_tool_merge_pr.py` (only this file)

## WHAT

One test, in the class that holds the mergeable-state refusals (or the review-state class if that fits better):

```python
def test_dirty_wins_over_threads_in_gate_feedback(
    self, mocks: Mocks, capsys: pytest.CaptureFixture[str]
) -> None:
```

## HOW

- Use the file's `mocks` fixture and its helpers `_feedback`, `THREAD`, `AlertGateResult`, `_run`.
- First review read (`mocks.pr_manager.get_pr_feedback`) stays clean (fixture default).
- `mocks.gate.return_value = AlertGateResult("clear", feedback=_feedback(threads=[THREAD]))`.
- `mocks.poll.return_value = "dirty"`.

## ALGORITHM

```
rc, out = _run(capsys)
assert rc == 1
assert out == "refused: dirty\n"
mocks.merge.assert_not_called()
```

## DATA

- None.

## Precondition

The test must pass against the unchanged code. If it fails, write one line to `pr_info/.blocked.txt` naming the actual stdout, and stop.

## TESTS

- `tests/cli/commands/test_gh_tool_merge_pr.py`.
- Slow / integration tests: none.
