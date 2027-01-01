# Step 3: traffic log, 304 answers are not logged spend

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement step 3
> only, tests first.

## WHERE

- `tools/github_traffic/unlogged_spend.py`, `live_spenders.py`, `README.md`
- `tests/tools/github_traffic/test_github_traffic.py`

## WHAT

```python
@dataclass(frozen=True)
class Request:  ...; cost: int          # 0 when the status (parts[6]) is "304", else 1

@dataclass
class Window:   ...; not_modified: Counter[datetime]

def logged_between(requests, before, after) -> tuple[int, int]   # (logged, 304)
```

## ALGORITHM

```
group_by_reset sort key: (r.used, -r.cost, r.ts)
build_windows: cost -> logged, processes, tokens; else not_modified
    first line: before_first = max(req.used - req.cost, 0)
    else: missing = req.used - highest - req.cost; if missing > 0: unlogged[slot] += missing
unlogged_rhythm: missing = after.used - before.used - after.cost
logged_between: same window and before[0] + req.cost <= req.used < after[0]
```

## HOW

- `print_window`: rows for the union of `logged`, `unlogged` and `not_modified`
  slots; extra `304` column; header adds `304 answers N`.
- `print_rhythm`: the logged column counts lines with `cost` only.
- `main` header: `# core: N logged requests, K answered with 304`.
- `watch`: the step line and `total_logged` use the logged number; the total line
  adds `304 answers K`.

## Docs

`README.md`: 304 answers are not counted as logged and are shown separately.
Treating them as free rests on GitHub's documentation until
MarcusJellinghaus/mcp-workspace#543 measures it; a redirect ending in 304 counts
as free.

## TESTS

- `test_github_traffic.py`: 304 not in logged, processes or tokens; unlogged
  correct with the 304 line before and after its paying line in time; an
  unmatched 304 value counts as unlogged; 304 first in a window
  (`before_first == used`); rhythm where the later line is 304; a slot with only
  304 lines is printed (`capsys`); `logged_between` returns both numbers and the
  `watch` total shows them. Update the existing `logged_between` assertion.
  A `capsys` test runs `main` (with `--dir` under `tmp_path`) on a log holding a
  304 line: the header reads `N logged requests, K answered with 304`, and the
  logged column of the `print_rhythm` section leaves the 304 line out.
- Slow or integration tests: none.
