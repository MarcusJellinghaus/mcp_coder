# Step 1 — `llm_permissions` scoped to explicit requests

See [summary.md](./summary.md), section "Per-request checks and permissions".

## WHERE

- `src/mcp_coder/utils/toolkit_runner.py` — `llm_permissions`
- `tests/utils/test_toolkit_permissions.py`

## WHAT

```python
def llm_permissions(
    project_dir: Path,
    provider: str,
    entry: str | None = None,
    *,
    requests: Sequence[str] | None = None,
) -> list[str]:
```

`requests`, when given, replaces the binding's request list (`entry` is then
ignored). Each request goes through the same `resolve_depth` fallback as the
entry path. `entry=None` and `requests=None` together still mean the union
over every action and depth.

## HOW

Keyword-only argument, so no existing caller changes. Update the docstring
(`Args:` names `requests`).

## ALGORITHM

```
if requests is None and entry is None: pairs = union over all actions/depths   # unchanged
else:
    bound = requests if requests is not None else loaded.config.bindings[entry]
    for request in bound: resolve depth → append (action, resolved) when not None
rest unchanged (dedupe, drop Bash( for non-Claude)
```

## DATA

Returns `list[str]`, deduplicated in declaration order, as today.

## Tests (write first)

In `tests/utils/test_toolkit_permissions.py`, using the `perm_project`
fixture:

- `requests=["check@standard"]` → `["Bash(npm run lint)", "mcp__tools__check"]`
  (depth falls back to `quick`), with no `Bash(npm test)`.
- `requests=["test@unattended"]` → `["Bash(npm test)", "Bash(npm run lint)"]`.
- `requests=[...]` wins over `entry` (pass both, assert only the requests'
  grants).
- `requests=[]` → `[]`.
- A non-Claude provider with `requests=["test@unattended"]` drops the `Bash(`
  entries.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement
> step 1 only. Write the tests in `tests/utils/test_toolkit_permissions.py`
> first, then add the keyword-only `requests` argument to
> `llm_permissions` in `src/mcp_coder/utils/toolkit_runner.py` as specified.
> Do not change any caller. Run the project's checks; all must pass. Make
> exactly one commit.
