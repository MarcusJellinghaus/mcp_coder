# Step 4 — Jenkins helpers, unit tests, fixture rewire, `test_jenkins_configured`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only.
> TDD: add the unit tests to `tests/test_external_config_checks.py` first, then the helpers in
> `tests/external_config_checks.py`, then rewire `jenkins_test_setup` and add
> `test_jenkins_configured`. Run the project's checks, then commit once.

## WHERE

- Modify `tests/external_config_checks.py`
- Modify `tests/test_external_config_checks.py`
- Modify `tests/jenkins_operations/integration_fixtures.py`
- Modify `tests/jenkins_operations/test_integration.py`

## WHAT

```python
# tests/external_config_checks.py
JENKINS_ENV: dict[str, str] = {
    "server_url": "JENKINS_URL",
    "username": "JENKINS_USER",
    "api_token": "JENKINS_TOKEN",
    "test_job": "JENKINS_TEST_JOB",
}

def jenkins_settings() -> dict[str, str | None]: ...
def missing_jenkins_config() -> list[str]: ...
```

```python
# tests/jenkins_operations/test_integration.py
@pytest.mark.jenkins_integration
def test_jenkins_configured() -> None: ...
```

## HOW

- `external_config_checks.py` imports `get_config_values` from `mcp_coder.utils.user_config`
  at module level.
- `jenkins_test_setup` (in `integration_fixtures.py`) calls `jenkins_settings()` once:
  `settings = jenkins_settings()`; `setup = {k: v for k, v in settings.items() if v}`;
  `if len(setup) < len(settings): pytest.skip(<existing message>)`; `yield setup`.
  The comprehension narrows the values to `str`, so no `cast` is needed. Keep the existing
  skip message text. Remove the inline env/config code and now-unused imports (`os`,
  `cast`, `Any`).
- `test_jenkins_configured` must **not** request the `jenkins_client` / `jenkins_test_setup`
  fixtures (they would skip before the test body runs). It builds the client itself.
- `test_download_logs.py` stays unchanged.

## ALGORITHM

```
jenkins_settings():
    values = {key: os.getenv(env) or None for key, env in JENKINS_ENV.items()}
    absent = [key for key, v in values.items() if not v]
    if absent: config = get_config_values([("jenkins", k, None) for k in absent])
               values[k] = config[("jenkins", k)] if it is a non-empty str else None
    return values
missing_jenkins_config():
    return [f"{JENKINS_ENV[k]} or [jenkins] {k} not set" for k, v in jenkins_settings().items() if not v]
```

Check test:

```
missing = missing_jenkins_config(); assert not missing, "jenkins not configured: " + "; ".join(missing)
s = {k: v for k, v in jenkins_settings().items() if v}   # narrows values to str (mypy strict)
client = JenkinsClient(s["server_url"], s["username"], s["api_token"])
parent = s["test_job"].rpartition("/")[0] or None
assert client.get_recent_builds(limit=1, path=parent), f"jenkins not configured: no builds in test_job's folder {parent!r}"
```

A `JenkinsError` from the call (bad token, unreachable server) also fails the test with its
message — no extra handling.

## DATA

`jenkins_settings()` → `{"server_url": str|None, "username": ..., "api_token": ..., "test_job": ...}`.
`missing_jenkins_config()` → `list[str]`, one entry per missing key.

## Tests

Patch env via `monkeypatch` and `external_config_checks.get_config_values`:

- all four env vars set → `missing_jenkins_config() == []`; `get_config_values` not called.
- no env, config provides all → `[]`.
- no env, config `None` for all → four entries, each naming its env var and config key.
- env provides some, config the rest → `[]`; `get_config_values` asked only for the absent keys.
