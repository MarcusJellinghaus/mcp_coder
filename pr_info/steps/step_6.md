# Step 6 — `jenkins_cell` contributor sets `JenkinsCell.excerpt`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 6** as described in
`pr_info/steps/step_6.md`. Step 5 is done (`RowMemory.build_excerpt`,
`BuildExcerpt`). Write the tests first, then the code. Only touch the files listed
under WHERE. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/assess/jenkins_cell.py`
- `tests/hub/core/assess/test_jenkins_cell.py`

## WHAT

```python
@dataclass(frozen=True)
class JenkinsCell:
    ...                                   # existing fields unchanged
    excerpt: LogExcerpt | None = None
    """Matched log lines of this build; only a build that ended failure,
    unstable or aborted while the hub ran."""
```

## HOW

- In `contribute`, after the build is chosen (part's newest, else
  `RowMemory.last_build`), look up `memory.build_excerpt` (memory may be `None`).
- Set `excerpt` only when `stored.build == (build.job_path, build.number)`.
  `JenkinsCell` has no job path, so compare against the chosen `BuildInfo`, never
  `cell.number`. No status check here: the source stores only problem builds and a
  finished build's result never changes.
- Update the module docstring (one sentence on the excerpt).

## ALGORITHM

```
memory = ctx.memory.get(facts.key)
stored = memory.build_excerpt if memory is not None else None
excerpt = stored.excerpt if stored and stored.build == (build.job_path, build.number) else None
draft.set_cell(JENKINS_CELL, JenkinsCell(..., excerpt=excerpt))
```

## DATA

`JenkinsCell.excerpt: LogExcerpt | None`, default `None` (existing equality tests
unchanged).

## Tests (write first, in `test_jenkins_cell.py`)

- Part's newest build #412 `failure`, memory `BuildExcerpt((JOB, 412), EXCERPT)` →
  `cell.excerpt == EXCERPT`.
- No part, `last_build` #412 from memory (build left the poll, past `KEEP_FINISHED`)
  → excerpt still shown.
- Part's newest build #413 (newer), excerpt stored for #412 → `cell.excerpt is None`.
- Same number on another job path → `None`.
- Memory without `build_excerpt` → `None`.
