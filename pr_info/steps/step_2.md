# Step 2 — One credentials function and a client factory; clear message for blank credentials

## LLM prompt

Read `pr_info/steps/summary.md` (section "Credentials design"), then implement this step
(`pr_info/steps/step_2.md`) only. TDD: tests first, then code. Run the summary's checks,
then commit with the message at the end.

## WHERE

- Modified: `src/mcp_coder/jenkins_operations/client.py`,
  `src/mcp_coder/cli/commands/coordinator/core.py`, `commands.py`, `__init__.py`,
  `src/mcp_coder/cli/commands/verify_jenkins.py`,
  `tools/jenkins_builds.py`, `tools/jenkins_watch.py`, `tools/jenkins_watch_since.py`
- Tests: new `tests/jenkins_operations/test_client_credentials.py`; modify
  `tests/cli/commands/coordinator/test_core.py`, `tests/cli/commands/test_verify_jenkins.py`,
  `tests/tools/conftest.py`, `tests/tools/test_jenkins_builds.py`,
  `tests/tools/test_jenkins_download_logs.py`, `tests/tools/test_jenkins_download_log.py`,
  `tests/tools/test_jenkins_watch.py`

## WHAT

```python
# client.py (below get_jenkins_config)
class JenkinsCredentialsError(ValueError):
    """Jenkins settings missing; ``missing`` names the setting keys."""
    def __init__(self, missing: list[str]) -> None: ...

def get_jenkins_credentials() -> tuple[str, str, str]: ...
def create_jenkins_client() -> JenkinsClient: ...
```

```python
# tools/jenkins_builds.py (moves to jenkins_tools/builds.py in step 6)
def make_client() -> JenkinsClient | None: ...
```

## HOW

- `get_jenkins_credentials` reads `get_jenkins_config()` (env > config file), strips
  values, treats `None`, `""` and whitespace as missing, raises
  `JenkinsCredentialsError(missing)` whose message is exactly the coordinator's current
  text: `"Jenkins configuration incomplete. Missing: {', '.join(missing)}\n"
  "Set via environment variables (JENKINS_URL, JENKINS_USER, JENKINS_TOKEN) or config file [jenkins] section"`.
- `create_jenkins_client` builds on it (see ALGORITHM). Module constant
  `_ENV_NAMES = {"server_url": "JENKINS_URL", "username": "JENKINS_USER", "api_token": "JENKINS_TOKEN"}`.
- Coordinator: delete `get_jenkins_credentials` from `core.py`; `commands.py` imports
  `get_jenkins_credentials` from `....jenkins_operations.client` next to `JenkinsClient`
  (keeps the 32 `commands.get_jenkins_credentials` / `commands.JenkinsClient` patches valid;
  "credentials, then `JenkinsClient(...)`" stays as is). Remove the
  `get_jenkins_credentials` re-export and `__all__` entry from coordinator `__init__.py`.
- `verify_jenkins`: replace `get_jenkins_config()` + `_configured()` with
  `server_url, username, api_token = get_jenkins_credentials()` inside the existing
  `try`; `except ValueError` (covers malformed TOML and `JenkinsCredentialsError`)
  returns `{}, {}`. Delete `_configured`. Keep constructing `JenkinsClient` itself inside
  its broad `try` (non-raising path). Update the function docstring (credentials come from
  `get_jenkins_credentials()`, which applies the env overrides).
- Tools: `tools/jenkins_builds.make_client` becomes
  `try: return create_jenkins_client()` / `except ValueError as e: print(e, file=sys.stderr); return None`;
  drop its `get_jenkins_config` / `JenkinsClient` usage.
  **Intended behaviour change:** the `except ValueError` also covers a `ValueError` raised
  while `create_jenkins_client` builds `JenkinsClient(url, user, token)`, e.g. for a
  malformed server URL. That used to be a traceback; now the tool prints the error text
  to stderr and exits 1 (watcher: 3). Only `ValueError` is caught: a `TypeError` (python-jenkins'
  rejection of a scheme-less URL) still propagates as before.
  Delete `make_client` from `tools/jenkins_watch_since.py` (and its now-unused imports);
  `tools/jenkins_watch.py` imports `make_client` from the sibling `jenkins_builds`
  (same sibling-import comment/ignores as the download tools). The watcher already
  returns 3 when `make_client()` is `None`.

## ALGORITHM

```
get_jenkins_credentials:
    config = get_jenkins_config()
    values = {k: (config.get(k) or "").strip() for k in ("server_url", "username", "api_token")}
    missing = [k for k, v in values.items() if not v]
    if missing: raise JenkinsCredentialsError(missing)
    return values["server_url"], values["username"], values["api_token"]
create_jenkins_client:
    try: url, user, token = get_jenkins_credentials()
    except JenkinsCredentialsError as e:
        names = ", ".join(_ENV_NAMES[k] for k in e.missing)
        raise ValueError(f"Jenkins not configured: missing {names}. Set the environment variables or ~/.mcp_coder/config.toml [jenkins].") from None
    return JenkinsClient(url, user, token)
```

## DATA

- `get_jenkins_credentials() -> ("https://j", "u", "t")`; error `.missing == ["api_token"]`.
- Tool stderr: `Jenkins not configured: missing JENKINS_TOKEN. Set the environment variables or ~/.mcp_coder/config.toml [jenkins].`

## Tests (first)

- `tests/jenkins_operations/test_client_credentials.py`:
  - move `TestGetJenkinsCredentials` from `test_core.py`; repoint its
    `core.get_config_values` patch to `mcp_coder.jenkins_operations.client.get_config_values`;
  - blank and whitespace values are missing; message starts with
    `Jenkins configuration incomplete. Missing: server_url`; `.missing` lists keys in order;
    `isinstance(err, ValueError)`;
  - `create_jenkins_client` returns the patched `client.JenkinsClient` instance; on
    missing settings raises `ValueError` containing `Jenkins not configured` and the env names.
- `test_core.py`: drop the moved class and its import (the file still holds the
  load/validate tests until step 3).
- `test_verify_jenkins.py`: repoint the `f"{_JENKINS}.get_jenkins_config"` patches (in
  `_patch_env` and the scheme-less test) to `mcp_coder.jenkins_operations.client.get_jenkins_config`;
  update the `_UNPATCHED` docstring. All existing tests must pass unchanged otherwise.
- `tests/tools/conftest.py` `client` fixture: patch
  `mcp_coder.jenkins_operations.client.get_jenkins_config` and
  `mcp_coder.jenkins_operations.client.JenkinsClient` instead of the `jenkins_builds` attributes.
- `test_jenkins_builds.py` / `test_jenkins_download_logs.py` / `test_jenkins_download_log.py`:
  the missing-setting tests patch the same two `client` attributes; add a blank-value case
  (`"api_token": "  "`) → exit 1, stderr contains `Jenkins not configured` and `JENKINS_TOKEN`,
  no traceback, client class not called.
- `test_jenkins_builds.py`: malformed-URL case — `get_jenkins_config` patched to a full
  config with `server_url` set to `"not a url"`, and `mcp_coder.jenkins_operations.client.JenkinsClient`
  patched with `side_effect=ValueError("Invalid Jenkins URL: not a url")` → `main([])`
  returns 1, stderr contains `Invalid Jenkins URL`, no traceback.
- `test_jenkins_watch.py`: new test — real `make_client`, `get_jenkins_config` patched to a
  blank token, `main(["--job", "A/Executor"])` returns 3 and stderr contains
  `Jenkins not configured`.

## Commit

`refactor(jenkins_operations): single credentials path and client factory`
