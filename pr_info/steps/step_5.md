# Step 5 — `pr_cell` shows the remembered PR number

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only (steps 1–4 are done: `RowMemory.last_pr_number` is written by `pr_health`, and `is_kept_closed` exists in `assess/kept_merged.py`).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/actions/open_pr.py` (docstrings only)
- `tests/hub/core/assess/test_pr_cell.py`
- `tests/hub/core/actions/test_open_pr.py`
- `tests/hub/core/actions/test_merge.py` (one test: Merge is not offered on kept rows)

## WHAT

```python
def _pr_url(facts: RowFacts, number: int | None) -> str | None:
    """Return ``<repo https url>/pull/<number>``; ``None`` without a number."""

class PrCellContributor:
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        # one new rule: a row with the merged flag and no open PR gets the remembered number
```

The existing open-PR branch uses `_pr_url` too (same URL as today: `RepoIdentifier.from_repo_url(facts.repo.repo_url).https_url + "/pull/N"`).

## HOW

- Import `is_kept_closed` from `.kept_merged`.
- Read `ctx.memory.get(facts.key)` for `last_pr_number`.
- A kept row ignores any leftover `PR` fact. The last fact may still show the PR as open until the next `pr_health` run, and a kept cell must never be `merge_ready`.
- Docstrings to update:
  - module docstring: "merged" with the remembered number, and the kept-row case;
  - `PrCell` ("`number` None = no open PR" → "no PR known: no open PR, and no remembered PR for a merged row");
  - `open_pr` module and `_applies` ("has an open PR" → "has a PR number: open, or remembered for a merged row").

## ALGORITHM

```
kept = is_kept_closed(draft, facts); memory = ctx.memory.get(facts.key)
remembered = memory.last_pr_number if memory is not None else None
label_flags = _label_flags(draft)
if kept and remembered is not None and not any(f.text == "merged" for f in label_flags):
    label_flags.append(PrFlag("merged", f"issue closed while PR #{remembered} was open"))
number = remembered if any(f.text == "merged" for f in label_flags) else None
health = None if kept else (facts.get(PR).value if facts.get(PR) else None)
# health None   -> if label_flags: PrCell(number=number, url=_pr_url(facts, number), flags=label_flags)
# no open PR    -> as today plus number=number, url=_pr_url(facts, number)
# open PR       -> unchanged (health.pr_number wins over the remembered number)
```

## DATA

The kept row's `PrCell(number=N, url=".../pull/N", flags=(PrFlag("merged", ...),), merge_ready=False)`. The PR column text becomes `#N · merged`; `columns/pr.py` needs no change.

## Tests (write first)

- **Kept rows** (closed, `selected_by=("kept_merged",)` → `context=True`):
  - remembered 42 and label `status-99` → `number=42`, URL ends `/pull/42`, flags `(merged, label status-99:merged)`;
  - remembered 42 and label `status-01` → a `merged` flag with source "issue closed while PR #42 was open";
  - label `status-99` with no remembered number → flags only, `number=None`;
  - a leftover open-PR `PR` fact with `merge_ready` health → `merge_ready=False`, and the number is the remembered one.
- **Open `status-99` rows:**
  - with `PR` health `pr_number=None` and remembered 42 → `number=42`, plus a CI-failing flag when `ci_failed`;
  - with no `PR` fact and remembered 42 → `number=42`.
- **Not merged:** an open `status-01` row with remembered 42 and health `pr_number=None` gets no number (no merged flag).
- **`merge_failed`:** a `status-99f` row with a remembered number gets no number.
- **Open PR:** `pr_number=7` with remembered 42 → `number=7` (unchanged behaviour).
- `test_open_pr.py`: `OPEN_PR` applies to a row whose cell is `PrCell(number=42, url=..., flags=(merged,))`.
- `test_merge.py`: `MERGE._applies` is `False` for a kept row's cell.
