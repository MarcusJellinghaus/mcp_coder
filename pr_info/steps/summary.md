# Summary — #1780: bring `jenkins_operations/client.py` (719 lines) under 650

Part of epic #1629. Pure move, no behaviour change. Rules:
`.claude/knowledge_base/refactoring_principles.md`, `docs/processes-prompts/refactoring-guide.md`.

## Goal

`src/mcp_coder/jenkins_operations/client.py` is 719 lines, ~606 of them `class JenkinsClient`.
Moving the module-level code alone is not enough: `create_jenkins_client` must stay
in `client.py` because tests patch `client.JenkinsClient`. So the shared core of the class
moves into a base class in a new module.

## Architectural / design changes

Before:

```
client.py
  _info_item, JenkinsError, _T, create_jenkins_client
  class JenkinsClient
    __init__, base_url, probe_session, _wrap_jenkins_error, _get_json, public methods
```

After:

```
client_base.py  (new, ~205 lines; no import from client.py)
  logger, _T, JenkinsError
  class JenkinsClientBase
    _client: Jenkins            # class-level annotation, set by the subclass __init__
    base_url, probe_session, _wrap_jenkins_error, _get_json

client.py  (~550 lines)
  _info_item, create_jenkins_client
  class JenkinsClient(JenkinsClientBase)
    __init__, all public methods
```

- **Dependency direction:** `client.py` → `client_base.py` → `diagnostics.py`. `client_base.py`
  never imports `client.py` (pylint R0401, cyclic import, is enabled).
- **`JenkinsError` lives in `client_base.py`.** The moved code raises it, so leaving it in
  `client.py` would create an import cycle. No re-export from `client.py` (no compatibility
  re-exports; mypy `no_implicit_reexport`). Every importer of
  `jenkins_operations.client.JenkinsError` switches to `jenkins_operations.client_base`.
  The package root `mcp_coder.jenkins_operations` still exports `JenkinsError` (now taken from
  `.client_base`), so its 15 importers are unaffected and not touched.
- **`JenkinsClientBase` is internal:** not exported from `jenkins_operations/__init__.py`.
- **`__init__` stays in `JenkinsClient`.** About 40 `@patch("mcp_coder.jenkins_operations.client.Jenkins")`
  sites, the `_JENKINS` constants and `conftest._mock_jenkins` resolve `Jenkins` in `client.py`.
  `client.JenkinsClient` and `create_jenkins_client` patches stay valid.
  `MagicMock(spec=JenkinsClient)` includes inherited members.
- **Logger:** `probe_session` and `_wrap_jenkins_error` log under
  `mcp_coder.jenkins_operations.client_base`. Nothing filters on the old name.
- **No stub methods on the base** (#1694 pattern). The only non-move lines in the class are the
  class statement, its docstring and `_client: Jenkins`.

## Allowed non-move edits (from the issue)

- the `JenkinsClientBase` class statement with docstring;
- the class-level annotation `_client: Jenkins` on the base;
- changing `JenkinsClient`'s base class;
- the module docstring and logger of `client_base.py`;
- `jenkins_operations/__init__.py` imports `JenkinsError` from `.client_base` (split the
  `# Client and exception` comment);
- the 23 other `JenkinsError` import rewrites;
- import adjustments the move forces in `client.py` and `client_base.py`.

## Files

Created:

- `src/mcp_coder/jenkins_operations/client_base.py`

Modified (source):

- `src/mcp_coder/jenkins_operations/client.py`
- `src/mcp_coder/jenkins_operations/__init__.py`
- `src/mcp_coder/cli/commands/coordinator/commands.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/sources/jenkins.py`

Modified (tests — import line only):

- `tests/cli/commands/coordinator/test_commands.py`
- `tests/cli/commands/coordinator/test_commands_capacity_gate.py`
- `tests/hub/core/test_engine_jenkins.py`
- `tests/hub/core/test_history_load.py`
- `tests/hub/core/cycles/test_launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot_outcome.py`
- `tests/hub/core/cycles/test_launch_bot_records.py`
- `tests/hub/core/sources/test_jenkins.py`
- `tests/hub/core/sources/test_jenkins_finished.py`
- `tests/jenkins_operations/test_client.py`
- `tests/jenkins_operations/test_client_artifacts.py`
- `tests/jenkins_operations/test_client_builds.py`
- `tests/jenkins_operations/test_client_errors.py`
- `tests/jenkins_operations/test_client_executors.py`
- `tests/jenkins_operations/test_client_job_url.py`
- `tests/jenkins_operations/test_client_overview.py`
- `tests/jenkins_operations/test_executor.py`
- `tests/jenkins_operations/test_integration.py`
- `tests/workflows/coordinator/test_cycle.py`
- `tests/workflows/coordinator/test_cycle_lock.py`

Not touched: `.importlinter` (its `mcp_coder.jenkins_operations.**` wildcards cover the new
module), `tach.toml`, `vulture_whitelist.py`, `conftest.py` files, `docs/hub/data-inventory/jenkins.md`
(dated line citations), `tools/workflow_timing/*` (import only `create_jenkins_client`),
and the 15 importers of the package root `mcp_coder.jenkins_operations`.

## Testing approach

No behaviour change, so no new tests and no test moves (as #1694). The existing tests build
`JenkinsClient` and cover the moved members through inheritance; they are the safety net.
Each step proves that no test was lost: the collect-only test count of the edited test files
is the same before and after the step.

## Steps

1. [step_1.md](./step_1.md) — create `client_base.py` with `JenkinsError`, rewrite its 24 importers.
2. [step_2.md](./step_2.md) — add `JenkinsClientBase`, move the four shared members, change `JenkinsClient`'s base.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for `client.py` (~550) and `client_base.py`.
- No import of `JenkinsError` from `jenkins_operations.client` remains in `src/` or `tests/`
  (search covers the parenthesised multi-line form).
- Collect-only test count of `tests/jenkins_operations` and of the other edited test files is unchanged.
- No behaviour change; mypy, ruff, pytest (unit), pylint, vulture, lint-imports and tach pass.
