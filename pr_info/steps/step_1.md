# Step 1 — Enable ruff C901 at 15 with the `noqa` baseline

## LLM prompt

> Read `pr_info/steps/summary.md` (design, placement rules, baseline table) and this file.
> Implement Step 1 only: select ruff `C901` with `max-complexity = 15` in `pyproject.toml`
> and add the baseline `# noqa: C901  # complexity baseline, <owner>` comment to every
> current hit, by hand, using the owner from the summary's table. Change no function body
> and add no other `noqa: C901`. Do not edit docs (Step 2). One commit.

## WHERE

- `pyproject.toml` — `[tool.ruff.lint]` and a new `[tool.ruff.lint.mccabe]` table.
- The 36 files of the baseline table in `summary.md` (`src/`, `tools/`, `tests/`).

## WHAT

No new functions or signatures. Two config edits and 42 one-line comment additions.

1. `pyproject.toml`, `[tool.ruff.lint] select`, directly after `"PLW",` (before the
   `PLC0415` comment):
   ```toml
       # C901: McCabe complexity, limit 15 (see [tool.ruff.lint.mccabe]); chosen over
       # radon / xenon in #1844 (C901 counts branches, not and/or). Existing hits carry
       # `# noqa: C901  # complexity baseline, <issue>` naming the issue that removes it.
       "C901",
   ```
2. `pyproject.toml`, new table after `[tool.ruff.lint.per-file-ignores]` (before
   `[tool.ruff.lint.pydocstyle]`):
   ```toml
   [tool.ruff.lint.mccabe]
   max-complexity = 15  # ruff default is 10
   ```
3. Baseline comment on each hit's `def` line:
   - plain: `def name(  # noqa: C901  # complexity baseline, #1885`
   - one-line signature: `def name() -> None:  # noqa: C901  # complexity baseline, #1885`
   - with an existing pylint pragma (5 lines, listed in `summary.md`):
     `def name(  # pylint: disable=...  # noqa: C901  # complexity baseline, #1893`
   - Claude CLI rows: `# noqa: C901  # complexity baseline, #1844 section C`

## HOW

- The `noqa` goes on the first line of the `def` — not the decorator, not the closing
  `) -> T:` line. Nested `body` functions get their own comment.
- Edit by hand; no auto-fix (`--add-noqa`), since each comment needs its owner.
- The red/green cycle replaces a unit test (no test reads the ruff config): ruff fails on
  the hits after edit 1–2 and passes after edit 3.

## ALGORITHM

```
edit pyproject.toml (select "C901", mccabe max-complexity = 15)
run the ruff check per directory (src/mcp_coder/<subpackages>, tools, tests) -> list of C901 hits (red)
for each hit: owner = row in summary.md table with same file + function
    if no row matches: write one line to pr_info/.blocked.txt and stop
    read the def line, append the baseline comment with that owner
rows with no hit (function already <= 15, e.g. #1766 landed): add no comment
run the ruff check again -> no C901 hits (green); then the project's usual checks
```

## DATA

- Expected red result: 42 `C901` findings (src 35, tools 6, tests 1), matching the table.
  Fewer is fine only if the missing ones are table rows that dropped to 15 or below.
- Final state: `noqa: C901` occurs once per remaining hit, every occurrence in the form
  `# noqa: C901  # complexity baseline, <owner>`, and nowhere else in the repo.

## Commit

`chore(ruff): enable C901 at max-complexity 15 with a noqa baseline`

Commit body: one line with the red run's result as proof that the gate fires, e.g.
`Without the baseline, ruff reports 42 C901 hits (src 35, tools 6, tests 1).`

The PR description must include this red-run line once, as proof that a function over
complexity 15 without a `noqa` fails ruff `C901` (issue Done-when; see `summary.md`).
