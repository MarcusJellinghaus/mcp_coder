# Step 2 — Claude provider check

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2) and this file. Implement step 2 only: add
> the tests to `tests/llm/providers/claude/test_claude_code_cli_streaming.py` first, then
> the check in `ask_claude_code_cli_stream`. Run pylint, mypy and the fast unit tests
> (`-n auto`, integration markers excluded); all must pass. One commit.

## WHERE

- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py`
- `tests/llm/providers/claude/test_claude_code_cli_streaming.py`

## WHAT

No new function. In `ask_claude_code_cli_stream`, directly before/after the
`configured_servers = load_mcp_server_names(...)` line (i.e. before the first `yield` and
before `stream_subprocess`):

```python
from ...claude_settings import raise_if_overridden

for warning in raise_if_overridden(
    Path(cwd or os.getcwd()),
    settings_file=settings_file,
    env={**os.environ, **(env_vars or {})},
):
    logger.warning(warning)
```

## HOW

- Generator semantics: the code runs on the first `next()`, so the
  `ClaudeSettingsEnvError` surfaces there, before the subprocess starts.
- The blocking `ask_claude_code_cli` and `prompt_llm` (streaming and blocking) all go
  through this function → every Claude call (workflows, iCoder prompts, verify's test
  prompt) is covered.
- Add `ClaudeSettingsEnvError` to the docstring's `Raises:` section.

## DATA

Nothing returned; raises `ClaudeSettingsEnvError` (subclass of `RuntimeError`).

## Tests (first)

Path assertions: on Windows `tmp_path` sits under `USERPROFILE`, so the scanner shows the
file as `~\...`. When checking the error text, match the key plus the path tail
(`"VIRTUAL_ENV" in msg and "settings.json" in msg`), never `str(tmp_path / ...)`.

- Guarded key in `tmp_path/.claude/settings.json`, `cwd=str(tmp_path)`; patch
  `stream_subprocess` and `_find_claude_executable` in the streaming module →
  `pytest.raises(ClaudeSettingsEnvError)` on `next(gen)`; `stream_subprocess` not called.
- Guarded key only in the file passed as `settings_file` → raises.
- Guarded key in `<dir>/settings.json` where `env_vars={"CLAUDE_CONFIG_DIR": dir}` → raises
  (env overlay is used).
- Clean settings → first event is the `stream_file` event as before.
