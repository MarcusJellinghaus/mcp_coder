# Step 3 — Builds overview query with `BuildInfo.label`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the code. Keep `get_recent_builds` and the
> default output of `build_tree_query` unchanged. Run all checks, then make
> exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/models.py`: `BuildInfo`
- `src/mcp_coder/jenkins_operations/builds.py`: pure functions
- `src/mcp_coder/jenkins_operations/client.py`: `_get_json`, `get_builds_overview`
- `tests/jenkins_operations/test_builds.py`: pure tests
- `tests/jenkins_operations/test_client_overview.py` (new): client tests,
  following the pattern of `test_client_builds.py` (`@patch(_JENKINS)`,
  `_mock_jenkins`)

## WHAT

`models.py`, `BuildInfo`. Add the last field
`label: str | None = None` and document it in the docstring: the `LABEL`
build parameter, set only by the overview query; `None` without one.

`builds.py`:

```python
_PARAMETERS = ",actions[parameters[name,value]]"

def build_tree_query(limit: int, parameters: bool = False) -> str: ...
    # parameters=True appends _PARAMETERS to the build fields of every level;
    # parameters=False output is byte-identical to today

def parameter_value(actions: Any, name: str) -> str | None: ...
    # value of build/queue parameter `name` from a Jenkins "actions" list

def select_overview(builds: list[BuildInfo], recent_limit: int) -> list[BuildInfo]: ...
    # every running build plus the newest `recent_limit` finished ones, newest first
```

`flatten_builds`: pass `label=parameter_value(build.get("actions"), "LABEL")`
into `BuildInfo`. Without `actions` in the response this is `None`, so
`get_recent_builds` results are unchanged.

`client.py`:

```python
_T = TypeVar("_T")

def _get_json(
    self,
    item: str,
    query: str,
    context: str,
    parse: Callable[[dict[str, Any]], _T],
    job_path: str | None = None,
) -> _T: ...

# No @log_function_call: the hub polls it every 10 s; the caller logs.
def get_builds_overview(self, paths: Iterable[str], recent_limit: int) -> list[BuildInfo]: ...
```

## HOW

- `_get_json` copies the error handling of `get_recent_builds`.
  - It calls `self._client.get_info(item=item, query=query)` and `parse`
    inside one `try`.
  - `JenkinsException` → `raise self._wrap_jenkins_error(e, context, job_path=job_path) from None`.
  - Any other `Exception` (`# pylint: disable=broad-exception-caught`) →
    `raise JenkinsError(f"{context}: {e}") from e`.
- `get_builds_overview` has no decorator; add a comment saying why (see summary).
- `get_recent_builds` is not changed.
- `client.py` is 661 of 750 lines: keep the new docstrings short and stay
  within the budget in `step_4.md` (≤ 706 lines after this step).

## ALGORITHM

```
parameter_value: for action in actions or []: skip non-dict;
    for p in action.get("parameters") or []: if p.get("name") == name:
        return value if isinstance(value, str) else None
    return None

select_overview: running = [b for b in builds if b.status == "running"]
    finished = sorted(non-running, key=timestamp, reverse=True)[:recent_limit]
    return sorted(running + finished, key=timestamp, reverse=True)

get_builds_overview: if recent_limit < 0: raise ValueError
    result = []
    for path in dict.fromkeys(paths):            # distinct, in order
        item = "/".join(f"job/{p}" for p in path.split("/") if p)
        result += self._get_json(item, build_tree_query(BUILDS_CAP, parameters=True),
            f"Failed to list builds under '{path}'",
            lambda tree: select_overview(flatten_builds(tree), recent_limit), job_path=path)
    return result                                 # one failing path raises JenkinsError
```

## DATA

`list[BuildInfo]`, grouped by path in input order, newest first within a
path. `BuildInfo.label` is a `str`, or `None` without a `LABEL` parameter.

## Tests (write first)

`test_builds.py`:

- `build_tree_query(30)` still equals the current output (the existing tests
  pin it). `build_tree_query(100, parameters=True)` contains
  `actions[parameters[name,value]]` once per nesting level (`MAX_DEPTH + 1`
  times) and otherwise equals the default query.
- `parameter_value`:
  - finds `LABEL` among several actions, including `{}` and `{"_class": ...}`
    entries;
  - returns `None` for no actions, `None` actions, a missing name, or a
    non-string value.
- `flatten_builds` on a build dict with `actions` → `label` set. That
  includes an unnamed running build (`displayName "#7"`, `building: True`).
  Without `actions` → `None`.
- `select_overview`:
  - keeps a running build older than every finished one;
  - keeps only the newest N finished;
  - `recent_limit=0` → running only;
  - the result is newest first.

`test_client_overview.py`:

- One `get_info` call per distinct path: `["A/Executor", "A/Executor"]` →
  one call with `item="job/A/job/Executor"` and
  `query=build_tree_query(100, parameters=True)`.
- Two paths → two calls; results concatenated in path order.
- A second path whose `get_info` raises `JenkinsException` → `JenkinsError`.
  No partial result.
- A malformed tree (build without `number`) → `JenkinsError`.
- `recent_limit=-1` → `ValueError` before any request.
- No ERROR is logged on failure: with `caplog.set_level(logging.DEBUG)`,
  `not any(r.levelno >= logging.ERROR for r in caplog.records)`. No logger
  filter: `log_function_call` would log through the decorated method's own
  module logger (`mcp_coder.jenkins_operations.client`).

## Commit

`feat(jenkins): add running and recent builds overview with LABEL`
