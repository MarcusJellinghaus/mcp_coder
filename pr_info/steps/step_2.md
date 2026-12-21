# Step 2 — `checks._run_check`: run one request

See [summary.md](./summary.md), section "Per-request checks and permissions".

## WHERE

- `src/mcp_coder/workflow_steps/rebase/checks.py`
- `tests/workflow_steps/rebase/test_checks.py`

## WHAT

```python
def _run_check(project_dir: Path, request: str) -> tuple[set[FailureKey], str]:
```

Loads the toolkit at the current checkout and runs one `action@depth` request.

`_run_all_checks` and `FixTexts` stay in this step: the engine still uses
them. Step 6 removes them.

## HOW

Same building blocks as `_run_all_checks`: `load_toolkit`, `run_request`, the
INFO line `"%s %s: %s (%s)"`, and `CheckRunError`. The toolkit is loaded on
every call. That is deliberate: a baseline run at `pre_sha` must load the old
commit's toolkit (issue decision 6).

## ALGORITHM

```
try: loaded = load_toolkit(project_dir)
except Exception as exc: raise CheckRunError(f"toolkit: {exc}")
started = monotonic(); result = run_request(loaded, project_dir, request)
logger.info("%s %s: %s (%s)", request, status, one-line summary, elapsed)
if result.status == "error": raise CheckRunError(f"{request}: {result.summary}")
keys = {f"{action}: {f.key}" for f in result.findings}
text = (result.fix_text or result.summary) if result.status == "findings" else ""
return keys, text
```

## DATA

- `keys`: `set[FailureKey]`, e.g. `{"test: tests/t.py::test_x"}`; empty for
  `ok` / `skipped`.
- `fix_text`: `str`; `""` unless the status is `findings`.

## Tests (write first)

New class `TestRunCheck` in `test_checks.py`, patching `_LOAD` / `_RUN` as the
existing tests do:

- `findings` → action-prefixed keys and `fix_text`.
- `findings` with an empty `fix_text` → `summary`.
- `ok` → `(set(), "")`; `skipped` → `(set(), "")`, and the line is logged.
- `error` → `CheckRunError` naming the request.
- `load_toolkit` raising → `CheckRunError("toolkit: ...")`.
- One INFO line containing `"<request> <status>: <summary> ("`.
- `run_request` is called with `(loaded, project_dir, request)`.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement
> step 2 only. Write the `TestRunCheck` tests in
> `tests/workflow_steps/rebase/test_checks.py` first, then add `_run_check` to
> `src/mcp_coder/workflow_steps/rebase/checks.py`. Keep `_run_all_checks` and
> `FixTexts` unchanged. Run the project's checks; all must pass. Make exactly
> one commit.
