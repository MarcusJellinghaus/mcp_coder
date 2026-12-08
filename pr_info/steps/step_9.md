# Step 9 — `tools/workflow_timing`: report workflow, step name, stream URL and tags

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff and
> `tests/tools/workflow_timing/`. Before finishing, run the full unit suite once. One commit.

## WHERE

- `tools/workflow_timing/_sources.py` — `mlflow_steps`.
- `tools/workflow_timing/logging_coverage.py` — constants, new pure helper `step_field_counts`,
  `mlflow_coverage` printing.
- New: `tests/tools/workflow_timing/test_logging_coverage.py` (the folder's `conftest.py` already
  puts the tool folder on `sys.path`; import with `importlib.import_module("_sources")` /
  `("logging_coverage")` like `test_llm_timing.py`).

## WHAT

```python
# _sources.py
_STEP_FILE = re.compile(r"^step_(\d+)_prompt\.txt$")
def mlflow_steps(since: float) -> list[dict[str, Any]]: ...   # same signature

# logging_coverage.py
_JENKINS_WORKFLOWS = ("create-plan", "review-plan", "implement", "review-implementation",
                      "create-pr", "fix-conflict", "fix-ci")
_WANTED_TAGS = ("workflow", "repo", "issue_number", "branch_name", "mcp_coder_version",
                "ci.job_name", "ci.build_number", "ci.build_url", "ci.executor")
def step_field_counts(steps: list[dict[str, Any]]) -> tuple[Counter[str], Counter[str], int]: ...
```

## HOW

`_sources.mlflow_steps`:
- tags query becomes `SELECT run_uuid, key, value FROM tags` → `dict[run_id, dict[key, value]]`.
- steps are listed from `step_N_prompt.txt` (written in phase 1, so failed steps count);
  per step read `step_N_all_params.json` and `step_N_conversation.json` when present
  (missing / unreadable → `{}`).
- Update the module and function docstrings (now reads tag values and per-step params).

`logging_coverage.mlflow_coverage`:
- keep the "turns with a logged step" table (session matching) as is;
- replace the field block with: steps per workflow (missing → `"unknown"`), then field coverage
  over Jenkins-workflow steps only, using `step_field_counts`.

## ALGORITHM

```
mlflow_steps: for each run folder, each step_N_prompt.txt:
    params = _load_json(folder / f"step_{n}_all_params.json"); conv = _load_json(.../conversation.json)
    row = {run_id, step: n, session_id: (conv.get("response_data") or {}).get("session_id"),
           workflow, step_name, branch_name, stream_file_url (from params),
           tags: tags.get(run_id, {}), has_duration_metric}
step_field_counts(steps):
    per_wf = Counter(s["workflow"] or "unknown" for s in steps)
    wf_steps = [s for s in steps if s["workflow"] in _JENKINS_WORKFLOWS]
    fields = Counter(); for s in wf_steps: count step_name, branch_name, session_id,
        stream_file_url, duration_ms metric, and f"tag {t}" for t in _WANTED_TAGS if s["tags"].get(t)
    return per_wf, fields, len(wf_steps)
```

## DATA

`mlflow_steps` row keys: `run_id`, `step`, `session_id`, `workflow`, `step_name`, `branch_name`,
`stream_file_url`, `tags` (`dict[str, str]`), `has_duration_metric`.
Printed output: a "steps per workflow" table incl. `unknown`, then
`step_name set`, `branch_name set`, `session_id set`, `stream_file_url set`, `duration_ms metric`
and one `tag <name>` line per `_WANTED_TAGS` entry, as % of Jenkins-workflow steps.

## Tests (write first) — `tests/tools/workflow_timing/test_logging_coverage.py`

- `mlflow_steps` with a temp SQLite DB (`runs(run_uuid, artifact_uri, lifecycle_stage, start_time)`,
  `tags(run_uuid, key, value)`, `metrics(run_uuid, key)`) and a temp artifact folder
  (`<artifact_uri path>/conversation_data/`), `_sources.mlflow_db` monkeypatched to the DB:
  - a failed step (only `step_1_prompt.txt` + `step_1_all_params.json`) is listed with its
    `workflow` / `step_name` and `session_id` `None`;
  - a successful step gets `session_id` from the conversation file and `stream_file_url` from params;
  - tag values are read (`row["tags"]["workflow"] == "implement"`).
- `step_field_counts`: steps with workflows `implement`, `prompt`, `None` → per-workflow counts
  include `unknown`; field counts and `n` cover only the `implement` step; `ci.build_url` counted
  only when set.
