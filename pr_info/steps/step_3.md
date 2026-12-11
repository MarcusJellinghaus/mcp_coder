# Step 3 — Hook: allow the two `--repo` forms

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
TDD: extend the tests first, then the hook. Run mypy, ruff and the targeted pytest
(`tests/tools/hooks/test_epic_run_operator_allow.py`, unit marker filter from CLAUDE.md).
One commit. The hook stays stdlib only.

## WHERE

- `tools/hooks/epic_run_operator_allow.py`
- `tests/tools/hooks/test_epic_run_operator_allow.py`

## WHAT

```python
MERGE_PR: re.Pattern[str]          # unchanged pattern
MERGE_PR_SECTION: re.Pattern[str] = re.compile(
    r"mcp-coder gh-tool merge-pr ([0-9]+) --repo ([A-Za-z0-9_][A-Za-z0-9_-]*)"
    r" > \.scratch/merge_pr_\2_\1\.log 2>&1"
)
MERGE_PR_REPO: re.Pattern[str] = re.compile(
    r"mcp-coder gh-tool merge-pr ([0-9]+)"
    r" --repo ([A-Za-z0-9][A-Za-z0-9._-]*)/([A-Za-z0-9][A-Za-z0-9._-]*)"
    r" > \.scratch/merge_pr_\2_\3_\1\.log 2>&1"
)
MERGE_PR_PATTERNS: tuple[re.Pattern[str], ...] = (MERGE_PR, MERGE_PR_SECTION, MERGE_PR_REPO)
```

## HOW

- `decide`: `if isinstance(command, str) and any(p.fullmatch(command) for p in MERGE_PR_PATTERNS): return ALLOW`.
- Comment block above the patterns: `\1` ties the log name to the **issue** number
  (`merge-pr`'s positional argument), not the PR number; the section or `owner` and `repo`
  names are in the log name too, so a `--repo` run never shares the local
  `merge_pr_<N>.log`. (The section form and the `owner/repo` form can coincide, e.g.
  section `a_b` and `a/b`; `/epic_run` uses only the `owner/repo` form.)
  Section class: a leading `_` allowed, no `.` (dotted names don't resolve through the
  config readers), no leading `-`. ASCII classes, not `\w`. Space form only (no `--repo=`).
- Module docstring: list the three allowed command shapes.

## ALGORITHM

None beyond `any(fullmatch)`.

## DATA

`decide` returns `ALLOW` or `None`, unchanged.

## Tests

Allowed (add to `test_decide_allows`):
- `mcp-coder gh-tool merge-pr 12 --repo mcp_coder > .scratch/merge_pr_mcp_coder_12.log 2>&1`
- `mcp-coder gh-tool merge-pr 12 --repo _private > .scratch/merge_pr__private_12.log 2>&1`
- `mcp-coder gh-tool merge-pr 479 --repo MarcusJellinghaus/mcp-workspace > .scratch/merge_pr_MarcusJellinghaus_mcp-workspace_479.log 2>&1`
- `owner/repo` with `.` and `_` in the repo name (`o/my.repo_x`).

Refused (add to `test_decide_abstains`):
- `--repo=mcp_coder` form; `--repo` without a value.
- Section name with `.` (`a.b`), leading `-` (`-x`), `..`, `/` tricks (`a/b/c`, `../x`, `/x`).
- `owner/repo` with a leading `.` or `-` in either part.
- Log name not matching: other number, other section, other owner/repo, `/` in the log name
  (`.scratch/merge_pr_o/r_12.log`), path outside `.scratch/`.
- Extra arguments: `--project-dir x` before or after `--repo`, a second `--repo`.
- Injection: `; rm -rf x`, `&& x`, `$(x)` / backticks inside the repo value, a trailing
  newline, `\nrm -rf x`.
- Non-ASCII letters or digits in the repo value (`é`, `١٢`).
- Missing `2>&1`, `>>` instead of `>`.
