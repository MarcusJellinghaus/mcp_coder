# Step 2 — No-issue session spec at run time

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only. Write the tests first, then the code. Run pylint, mypy, `mcp__mcp-tools-py__run_lint_imports_check` and the fast pytest set, run the formatter, and make exactly one commit. Existing vscodeclaude tests must stay green unchanged.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/types.py` — `SessionSpec.issue_number`
- `src/mcp_coder/workflows/vscodeclaude/templates.py` — new `REPO_BANNER_TEMPLATE`
- `src/mcp_coder/workflows/vscodeclaude/session_setup.py` — `render_banner`, `orchestrate`, `_claude_settings_ok`
- `src/mcp_coder/workflows/vscodeclaude/workspace.py` — annotation only: `create_startup_script(issue_number: int | None, ...)`; update its `issue_number` docstring line in place (no new lines: the file is at 731/750)
- Tests (no new test file):
  - `tests/workflows/vscodeclaude/test_session_setup_flow.py` — orchestrate, banner and settings-scan tests. It is the only test module the `.importlinter` `subprocess_isolation` contract exempts, so its `_FakeRun` / `subprocess.CompletedProcess` can be reused there;
  - `tests/workflows/vscodeclaude/test_session_spec.py` — spec round-trip;
  - `tests/workflows/vscodeclaude/test_workspace_startup_script.py` — `create_startup_script` with `issue_number=None`.

## WHAT

- `SessionSpec.issue_number: int | None` (field order unchanged; `None` = repo session without an issue).
- `REPO_BANNER_TEMPLATE` (placeholders `emoji`, `repo`, `issue_url`), no title, no intervention warning:
  ```
  ==========================================================================
  {emoji} Repo session - {repo} (no issue)
  URL:    {issue_url}
  ==========================================================================
  ```
- `render_banner(spec)`: first branch `if spec.issue_number is None: return REPO_BANNER_TEMPLATE.format(...)`.
- `orchestrate`: first branch becomes `if spec.is_intervention or spec.issue_number is None:` → bare `claude` (`build_claude_argv(spec)`), return. Must come before `if not cmds: return`.
- `_claude_settings_ok`: skip the scan only when `spec.issue_number is not None and not (spec.is_intervention or spec.commands)`. Update the docstring: a no-issue session starts Claude and is always checked.

## ALGORITHM

```
render_banner: if issue_number is None -> repo banner (no intervention text)
orchestrate:   if is_intervention or issue_number is None -> run bare claude; return
               ... unchanged ...
_claude_settings_ok: if issue_number is not None and not (is_intervention or commands): return True
                     ... unchanged scan ...
```

## DATA

No-issue spec: `SessionSpec(issue_number=None, title="", repo=<short name>, status="", issue_url=<repo https url>, emoji="📋", commands=[], ..., is_intervention=False)`.

## Tests (write first)

In `test_session_setup_flow.py`, reuse its `_FakeRun` / `_RUN_TARGET` (`session_setup.subprocess.run` patched at one point) and patch `scan_claude_settings_env` in `session_setup`:

- `render_banner` of a no-issue spec contains the repo and URL, no `Issue #`, no `INTERVENTION`.
- `orchestrate` with a no-issue spec (`commands=[]`) runs exactly one `subprocess.run` with `build_claude_argv(spec)` (bare, no prompt).
- `orchestrate` with an issue spec and `commands=[]` still runs nothing (regression).
- `_claude_settings_ok` with a no-issue spec calls the scan; with errors it returns `False` (patch `input`).

In `test_session_spec.py`:

- `write_session_spec` / `read_session_spec` round-trip with `issue_number=None`.

In `test_workspace_startup_script.py`:

- `create_startup_script(folder, issue_number=None, issue_title="", status="", repo_name="coder", issue_url="https://github.com/owner/coder", is_intervention=False, mcp_coder_install_path=tmp_path)` writes a spec with `issue_number is None`, `commands == []`, `is_intervention is False` (patch `workspace.platform.system` → `"Windows"` and `workspace.get_vscodeclaude_config` → `None`, as existing startup-script tests do).
