# Summary — #1948 Credential check test per external test group

## Goal

In a scheduled run of an external test group (weekly Jenkins job, MarcusJellinghaus/AutoRunner#99)
a group whose configuration is missing must not pass silently by skipping. Each external group
gets **one check test** that carries the group's marker and **fails** (not skips), naming what is
missing. The group's other tests keep skipping as today.

| Group marker | Check test | File |
|---|---|---|
| `langchain_integration` | `test_langchain_configured` | `tests/llm/providers/langchain/test_langchain_integration.py` |
| `claude_cli_integration` | `test_claude_cli_configured` | `tests/llm/providers/claude/test_claude_integration.py` |
| `copilot_cli_integration` | `test_copilot_cli_configured` | `tests/llm/providers/copilot/test_copilot_integration.py` |
| `jenkins_integration` | `test_jenkins_configured` | `tests/jenkins_operations/test_integration.py` |
| `llm_integration` | `test_llm_configured` | `tests/integration/test_verify_llm_integration.py` |

`install_integration`, `toolkit_integration`, `crash_logging_integration` (local) and
`hub_probe_integration` (manual) get no check test.

## Architecture / design

- **One shared helper module** `tests/external_config_checks.py`, without any `pytestmark`.
  It holds one public `missing_<group>_config() -> list[str]` per group. An empty list means
  "configured"; each entry is a human-readable sentence naming one missing item.
  The llm helper reuses the other helpers, so they live in one module instead of
  importing across group directories. Callers import it directly (the same pattern as
  `tests/jenkins_operations/integration_fixtures.py`); the root conftest does not.
- **Unit tests** in `tests/test_external_config_checks.py`, no marker, so they run in CI's
  `unit-tests` job and cover the fail path of every offline branch. All external effects are
  patched (env, config, package lookup, executable finders, `ask_*` calls).
- **Check test pattern** (every group):
  `missing = missing_<group>_config(); assert not missing, "<group> not configured: " + "; ".join(missing)`.
- **Skip sites:** only the two skip helpers the issue names are rewired:
  `_require_langchain_config` (uses the private `_missing_langchain_credentials()`, so its scope
  stays as today) and the `jenkins_test_setup` fixture (uses `jenkins_settings()` /
  `missing_jenkins_config()`). Other skip sites (`require_claude_cli`, `require_copilot_cli`,
  `_find_mcp_workspace`, `_find_mcp_config`, the `importorskip` calls, the
  "no builds" skip in `test_download_logs.py`) stay unchanged; their failing counterpart lives
  in the helper.
- **Login detection (Claude / Copilot):** the helper sends one minimal real prompt
  (`"Reply with OK"`) in a temporary directory as `cwd`, so no project `.mcp.json` interferes.
  Claude auth failures arrive as `LLMAuthError` whose message already carries
  "Run `claude`, then `/login`." (built by `build_cli_failure`); Copilot failures are reported
  with the raw CLI stderr.
- **Jenkins:** `missing_jenkins_config()` is offline (env → `[jenkins]` config). The check test
  then makes **one online call**, `get_recent_builds(limit=1, path=<test_job folder>)`, the
  failing counterpart of the "no builds in test_job's folder" skip.
- **llm:** `missing_llm_config()` = mlflow installed + provider from `resolve_llm_method(None)`
  (invalid provider → listed as missing) + that provider's helper
  (`claude` / `copilot` / `langchain`).
- **Marker constraints:** check tests carry their group marker so `_isolate_claude_settings`
  (root conftest) and `_tmp_home` (langchain conftest) leave the real credentials visible.
  No new marker is registered.
- **Package checks** use `importlib.util.find_spec` and treat `ValueError`/`ImportError` as
  "not installed" — the langchain conftest may have put `MagicMock`s into `sys.modules`.
- **Documented exception** to "tests for optional resources should skip, not fake" in
  `.claude/knowledge_base/python.md`.

## Files

Created:
- `tests/external_config_checks.py` — `missing_*_config()` helpers
- `tests/test_external_config_checks.py` — unit tests of the helpers

Modified:
- `tests/llm/providers/langchain/test_langchain_integration.py` — `_require_langchain_config` uses helper; `test_langchain_configured`
- `tests/llm/providers/claude/test_claude_integration.py` — `test_claude_cli_configured`
- `tests/llm/providers/copilot/test_copilot_integration.py` — `test_copilot_cli_configured`
- `tests/jenkins_operations/integration_fixtures.py` — fixture uses `jenkins_settings()` / `missing_jenkins_config()`
- `tests/jenkins_operations/test_integration.py` — `test_jenkins_configured`
- `tests/integration/test_verify_llm_integration.py` — `test_llm_configured`
- `.claude/knowledge_base/python.md` — one line naming the exception

No `src/` changes.

## Steps

1. langchain helper + unit tests + rewire `_require_langchain_config` + `test_langchain_configured`
2. Claude helper + unit tests + `test_claude_cli_configured`
3. Copilot helper + unit tests + `test_copilot_cli_configured`
4. Jenkins helpers + unit tests + rewire `jenkins_test_setup` + `test_jenkins_configured`
5. llm helper + unit tests + `test_llm_configured`
6. `python.md` exception line
