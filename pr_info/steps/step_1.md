# Step 1 — Add the `gh-tool epic-run-hook` command

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`:
> add the command `mcp-coder gh-tool epic-run-hook`, carrying the decision logic of
> `tools/hooks/epic_run_operator_allow.py` unchanged, and move its tests. Do not touch the
> agent file, the script itself or `init.py` (later steps). Tests first, then the code; all
> checks pass; one commit.

## WHERE

- New: `src/mcp_coder/cli/commands/epic_run_hook.py`
- Moved: `tests/tools/hooks/test_epic_run_operator_allow.py` →
  `tests/cli/commands/test_epic_run_hook.py` (use `move_file`, keeps history); then delete
  `tests/tools/hooks/` (only `__init__.py` is left).
- Modified: `src/mcp_coder/cli/registry.py`, `tests/cli/test_help.py`, `docs/cli-reference.md`,
  `docs/cli-details.md`, `vulture_whitelist.py`: add `_.configure_epic_run_hook` next to the other `configure_*`
  registry targets (around line 862, after `_.configure_merge_pr`). The registry reaches
  it only through a string.

## WHAT

`epic_run_hook.py` (stdlib only: `argparse`, `json`, `re`, `sys`):

```python
ALLOWED_TOOLS: frozenset[str]            # unchanged from the script
MERGE_PR, MERGE_PR_SECTION, MERGE_PR_REPO: re.Pattern[str]   # unchanged, with their comment
MERGE_PR_PATTERNS: tuple[re.Pattern[str], ...]
ALLOW: dict[str, object]                 # unchanged
DENY: dict[str, object]                  # unchanged, same reason text

def decide(payload: object) -> dict[str, object] | None: ...      # unchanged
def execute_epic_run_hook(args: argparse.Namespace) -> int: ...   # was main()
def configure_epic_run_hook(parser: argparse.ArgumentParser) -> None: ...
```

- Module docstring: the script's docstring, first line changed to
  `gh-tool epic-run-hook: PreToolUse allow hook of the epic-run-operator agent.`; drop
  "Stdlib only, so the hook runs in any Python"; add that the agent's frontmatter hook runs
  it as `mcp-coder gh-tool epic-run-hook`, so stdout must hold only the decision JSON.
- `execute_epic_run_hook`: body of the old `main()`; `del args` (the command takes no
  arguments; the parameter name `args` is required by the registry's handler signature test).
- `configure_epic_run_hook`: sets `parser.description` (reads a Claude Code `PreToolUse`
  payload on stdin, prints an allow / deny decision as JSON, always exit 0) and adds no
  arguments.

## HOW

`registry.py`:

- New `CommandEntry` directly after `"gh-tool merge-pr"`:

  ```python
  CommandEntry(
      "gh-tool epic-run-hook",
      "Allow hook of the epic-run-operator agent: decide one tool call from stdin",
      handler=f"{_CMD}.epic_run_hook:execute_epic_run_hook",
      configure=f"{_CMD}.epic_run_hook:configure_epic_run_hook",
  ),
  ```

- `HELP_CATEGORIES`, TOOLS: insert `"gh-tool epic-run-hook"` after `"gh-tool merge-pr"`.
- gh-tool's `required_error` stays as it is ("e.g." list).

`docs/cli-reference.md`:

- Tools table: row after `gh-tool merge-pr`, description exactly the registry summary:
  `| [`gh-tool epic-run-hook`](#gh-tool-epic-run-hook) | <summary> |`
- Section `### gh-tool epic-run-hook` after the `merge-pr` section (with `---` separators):
  the `PreToolUse` hook of the `epic-run-operator` agent; reads the payload JSON on stdin,
  prints allow for the three MCP write tools and for the exact redirected `merge-pr` command
  shapes, deny for any other `Bash` call, nothing otherwise; always exit 0. Not for manual
  use. Link the patterns: `[patterns](repository-setup/agent-permissions.md)`. Name no
  `--flag` that the command does not have (`tests/docs/test_cli_reference.py` checks flags
  per section; `--repo` would fail — write "the `merge-pr` forms with and without a repo
  option" or link to the patterns instead).
- End the section with a link to the details:
  `[Details](cli-details.md#gh-tool-epic-run-hook)`.

`docs/cli-details.md`:

- New section `## gh-tool epic-run-hook` at the end of the file, a few lines:
  - stdout holds only the decision JSON (the agent's hook reads it), so the command must log
    nothing to stdout;
  - it runs through the installed mcp-coder on `PATH`, also in the mcp_coder checkout: a
    change applies only after the tool env is updated;
  - an mcp-coder too old to know the command exits 2 with `invalid choice`, which blocks the
    call (never an allow); exit 1 / 127 (incomplete install, command missing) is a
    non-blocking error, so normal permission handling applies.
- Do not touch the `init` section here (step 3).

## ALGORITHM (`execute_epic_run_hook`, unchanged from `main()`)

```
try: payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
except (UnicodeDecodeError, ValueError): return 0
decision = decide(payload)
if decision is not None: sys.stdout.write(json.dumps(decision))
return 0
```

## DATA

- `decide` → `ALLOW`, `DENY` or `None` (unchanged).
- `execute_epic_run_hook` → always `0`; stdout: one JSON object or nothing.

## TESTS (write first)

`tests/cli/commands/test_epic_run_hook.py` (moved file):

- Replace the file-path loader (`_HOOK_PY`, `_load()`, `importlib.util`) with
  `from mcp_coder.cli.commands import epic_run_hook as hook`.
- Module docstring: `Unit tests for the gh-tool epic-run-hook command.`
- Keep every `decide` case (allow / deny / abstain) unchanged.
- `_run_main`: call `hook.execute_epic_run_hook(argparse.Namespace())` instead of
  `hook.main()`.
- New: one subprocess test that the CLI's stdout holds only the decision:

  ```
  env = os.environ minus BUILD_URL and MCP_CODER_PROJECT_DIR   # else a log file is written
  result = subprocess.run([sys.executable, "-m", "mcp_coder", "gh-tool", "epic-run-hook"],
                          input=json.dumps(_bash(_MERGE_PR)).encode("utf-8"),
                          capture_output=True, env=env, timeout=120, check=False)
  assert result.returncode == 0
  assert json.loads(result.stdout.decode("utf-8")) == hook.ALLOW
  ```

`tests/cli/test_help.py`, `test_help_categories_contains_all_commands`: add
`"gh-tool epic-run-hook"` to `expected_commands`, count `32` → `33`, and to the TOOLS tuple
after `"gh-tool merge-pr"`.

Registry, help anti-drift and CLI-reference tests derive from `COMMANDS` and need no edit;
they must pass.

Slow / integration tests: none (the subprocess test is a plain unit test, about 1-2 s).
