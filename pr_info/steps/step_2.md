# Step 2 — `gh` argv rule in `check_forbidden_calls.py`

See [summary.md](summary.md) for context. Requires step 1.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2 only,
> test first: parametrize the `git` argv tests over `git`/`gh` and add a clean case, see
> them fail for `gh`, then add the `gh` rule to `tools/check_forbidden_calls.py` and
> update its docstring and the two docs. Run the checks listed at the end; all must pass.
> One commit.

## Precondition

`search_files` with pattern `\[\s*"gh"`, glob `src/**/*.py` must return no matches.
If it returns any, write one line to `pr_info/.blocked.txt` naming the file and stop
(the rule has no allowlist).

## WHERE / WHAT / HOW

### 1. Tests first — `tests/tools/test_check_forbidden_calls.py`

Turn the two existing `git` argv tests into parametrized tests over `("git", "gh")`;
the rule id equals the command name:

```python
@pytest.mark.parametrize("cmd", ["git", "gh"])
def test_argv_single_line(cmd: str) -> None:
    hits = find_violations("src/mcp_coder/x.py", f'execute_command(["{cmd}", "status"])\n')
    assert len(hits) == 1
    assert hits[0].startswith(f"src/mcp_coder/x.py:1: [{cmd}]")


@pytest.mark.parametrize("cmd", ["git", "gh"])
def test_argv_multi_line_reports_bracket_line(cmd: str) -> None:
    text = f'import os\n\ncmd = [\n    "{cmd}",\n    "fetch",\n]\n'
    hits = find_violations("src/mcp_coder/x.py", text)
    assert len(hits) == 1
    assert hits[0].startswith(f"src/mcp_coder/x.py:3: [{cmd}]")


def test_gh_prefix_is_not_hit() -> None:
    assert find_violations("src/mcp_coder/x.py", 'cmd = ["github", "x"]\n') == []
```

Run the file: the `gh` cases of the two parametrized tests must fail; the clean case
passes.

### 2. `tools/check_forbidden_calls.py`

- `RULES`: add right after the `git` rule:

  ```python
  Rule(
      "gh",
      (re.compile(r'\[\s*"gh"'),),
      ("src",),
      (),
      "use `mcp_coder.mcp_workspace_github`",
  ),
  ```

- Module docstring:
  - Summary line → `Fail if ``src/`` runs git, gh or quality tools as a subprocess.`
  - Add after the `git` bullet:
    `- ``gh``: an argv list starting with ``"gh"``, also split across lines. Use`
    `  ``mcp_coder.mcp_workspace_github`` instead.`
  - "Out of scope" line → `Out of scope: tests, shell text in ``command_templates.py``,`
    `and scripts under ``tools/``.` (drop `gh` calls).

### 3. `docs/architecture/enforcement.md`, "Shim boundary", first paragraph

- Its last sentence → "… so the `git` and `gh` rules in `RULES` in
  [`tools/check_forbidden_calls.py`](../../tools/check_forbidden_calls.py) guard literal
  argv lists."
- First sentence → "Git, GitHub and the `mcp_workspace` git/GitHub operations are reached
  only through the shims `mcp_coder.mcp_workspace_git` and
  `mcp_coder.mcp_workspace_github`." (the next sentence, pointing to `ignore_imports` for
  the full list of allowed importers, stays as step 1 wrote it).

### 4. `docs/repository-setup/quality-and-security-checks.md`, `forbidden-calls` bullet

`literal ["git", …] argv lists` → ``literal `["git", …]` / `["gh", …]` argv lists``.

## ALGORITHM

Unchanged: `find_violations` loops over `RULES`; for each rule whose root covers the
path, every regex match yields `"<path>:<line>: [<rule id>] <message>"`, line =
newlines before the match + 1.

## DATA

`RULES: tuple[Rule, ...]` gains one entry (now `git`, `gh`, `quality-tools`). Hit format
unchanged, e.g. `src/mcp_coder/x.py:1: [gh] use `mcp_coder.mcp_workspace_github``.

## Checks

1. `run_pytest_check(extra_args=["-n", "auto", "tests/tools/test_check_forbidden_calls.py"])`
2. Run the script on the repo: `tools/forbidden_calls_check.bat` (or `.sh`) — must print
   `OK: no forbidden calls`.
3. `run_format_code`, `run_pylint_check`, `run_mypy_check`, `run_ruff_check`,
   `run_lint_imports_check`
4. Fast unit tests (marker exclusions from CLAUDE.md).

## Commit

`ci(forbidden-calls): forbid gh argv in src/`
