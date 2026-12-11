# Step 1 — Hook script for `epic-run-operator`, unit tests, CI watch list

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> TDD: write `tests/tools/hooks/test_epic_run_operator_allow.py` first, then the script.
> Run mypy, ruff and the targeted pytest (unit-marker filter from CLAUDE.md,
> `extra_args=["tests/tools/hooks/test_epic_run_operator_allow.py"]`), format, commit once.

## WHERE

- create `tools/hooks/epic_run_operator_allow.py` (new folder `tools/hooks/`, no `__init__.py`)
- create `tests/tools/hooks/__init__.py` (empty; `tests/tools/` and `tests/tools/mlflow/` are packages)
- create `tests/tools/hooks/test_epic_run_operator_allow.py`
- modify `.github/workflows/ci.yml` — `WATCH_LIST`

## WHAT

```python
"""PreToolUse allow hook of the epic-run-operator agent.

Allows the agent's MCP write tools and exactly one Bash command,
``mcp-coder gh-tool merge-pr <N>``. Anything else gets no decision.
"""

ALLOWED_TOOLS: frozenset[str]  # git_branch, git_branch_delete, github_issue_set_status (full mcp__mcp-workspace__ names)
MERGE_PR: re.Pattern[str]      # re.compile(r"mcp-coder gh-tool merge-pr [0-9]+")
ALLOW: dict[str, object]       # {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}

def decide(payload: object) -> dict[str, object] | None: ...
def main() -> int: ...

if __name__ == "__main__":
    sys.exit(main())
```

Stdlib only (`json`, `re`, `sys`). Docstrings say why: `fullmatch` because `$` accepts a
trailing newline; `[0-9]` because `\d` accepts non-ASCII digits.

## ALGORITHM

```
decide(payload):
    not a dict -> None
    tool_name in ALLOWED_TOOLS -> ALLOW
    tool_name == "Bash" and tool_input is a dict and command is a str
        and MERGE_PR.fullmatch(command) -> ALLOW
    else -> None

main():
    try payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (UnicodeDecodeError, ValueError): return 0
    decision = decide(payload); if decision: sys.stdout.write(json.dumps(decision))
    return 0          # never exit 2: the hook never blocks, it only allows or abstains
```

## DATA

- Input (Claude Code hook stdin): `{"tool_name": str, "tool_input": {"command": str, ...}, ...}`.
- Output: the `ALLOW` JSON on stdout, or nothing. Exit code always 0.

## Tests (`tests/tools/hooks/test_epic_run_operator_allow.py`)

Load the script by path (pattern of `tests/tools/test_check_forbidden_calls.py`:
`importlib.util.spec_from_file_location`), not as a package — `tools/hooks/` has no
`__init__.py`.

- parametrized **allowed**: each of the three MCP tool names (any `tool_input`);
  `Bash` with `mcp-coder gh-tool merge-pr 12`.
- parametrized **no decision** (`decide(...) is None`):
  - `Bash`: `mcp-coder gh-tool merge-pr 12; rm -rf x`, `"mcp-coder gh-tool merge-pr 12\nrm -rf x"`,
    `gh pr merge 12`, `mcp-coder gh-tool merge-pr 12 --project-dir x`,
    `"mcp-coder gh-tool merge-pr 12\n"`, `mcp-coder gh-tool merge-pr ١٢` (Arabic-Indic digits);
  - `Bash` without `tool_input` / with a non-str `command`;
  - another tool: `mcp__mcp-workspace__git_push`;
  - a non-dict payload (`[]`).
- `main()` end to end, no subprocess: `monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))`,
  `capsys` for stdout:
  - allowed payload → returns 0, stdout parses to `ALLOW`;
  - refused payload → returns 0, stdout empty;
  - invalid JSON bytes (`b"{"`) and invalid UTF-8 (`b"\xff"`) → returns 0, stdout empty.

## CI watch list

`.github/workflows/ci.yml`:

```
WATCH_LIST=(/pyproject.toml /.claude/agents/ /.claude/skills/ /.github/workflows/)
→
WATCH_LIST=(/pyproject.toml /.claude/agents/ /.claude/skills/ /.github/workflows/ /tools/hooks/)
```

## Done when

Targeted tests pass; mypy and ruff clean (`tools/` is a script directory, so both cover it);
one commit: `feat(epic_run): add allow hook script for epic-run-operator`.

Step 3 changes `MERGE_PR` to the redirect form (live-test outcome).
