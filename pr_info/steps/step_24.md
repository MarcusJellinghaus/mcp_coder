# Step 24 — Split `toolkit_rows`

Read `pr_info/steps/summary.md` first. Extract function, behaviour unchanged, in
`src/mcp_coder/cli/commands/verify/project_toolkit.py`; remove the `noqa: C901` of `toolkit_rows`.

## LLM prompt

> Implement step 24 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_24.md`.
> Split `toolkit_rows` into three private helpers (verify per action, shared-item rows, one action group's rows).
> Rows and return value identical. Remove its `noqa: C901`; no new one. One commit.

## WHERE

`src/mcp_coder/cli/commands/verify/project_toolkit.py`; tests in `tests/cli/commands/verify/test_project_toolkit.py`.

## WHAT

```python
def _verify_actions(
    loaded: LoadedToolkit, project_dir: Path, actions: list[str], verify_toolkit: VerifyToolkitFn
) -> tuple[dict[str, list[VerifyItem]], dict[str, str]]:  # (returned, raised)

def _shared_rows(
    returned: dict[str, list[VerifyItem]], symbols: dict[str, str], indent: int
) -> tuple[set[_ItemKey], list[Row]]:  # (shared keys, rows shown once)

def _group_rows(
    action: str, loaded: LoadedToolkit, requests, ran, ran_any, command: bool,
    returned, raised, shared: set[_ItemKey], symbols: dict[str, str], indent: int,
) -> list[Row]

def toolkit_rows(project_dir, symbols, out, *, indent=4, verify_toolkit) -> bool  # unchanged signature
```

## HOW

`toolkit_rows` keeps loading the toolkit, the Toolkit row, the requests / groups computation and the `ok`
aggregation; the three blocks move verbatim into the helpers (`multi = len(returned) >= 2` is derived inside the
helpers that need it).

## ALGORITHM

```
loaded = load_toolkit(...) (error row on ValueError); add Toolkit row
requests, actions, groups, ran, ran_any = ... (unchanged)
returned, raised = _verify_actions(...)
shared, rows = _shared_rows(returned, ...); out.add(*rows); ok = no failure marker in rows
for action in groups: group = _group_rows(...); if group: out.add(header, *group); ok &= no failure in group
return ok
```

## DATA

Unchanged.

## Tests

Existing `test_project_toolkit*.py` pass unchanged. If a branch of the old function has no test (e.g. a `format`
verify raising → `[ERR]`, other action raising → `[WARN]`), add it first against the unchanged code in this commit.
