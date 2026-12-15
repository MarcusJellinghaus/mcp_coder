# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/hub/core/app.py:227` — low — `pr_created_filter` rebuilds the label lookup by hand (`build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]`). `hub/core/actions/labels.py:14` already has `workflow_label_names()`, which returns the same map. Reuse it to remove the duplicate.
`src/mcp_coder/hub/core/app.py:267` — low — `build_watch_engine(sources=...)` takes a ready-made list, so injected sources can't use the scope the call returns. The tests work around this with a late-bound `scopes` list (`tests/hub/core/test_app_watch.py:127`). If `sources` were a factory taking the scope (e.g. `Callable[[WatchScope], Sequence[FactSource]]`), the workaround would go away.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/app.py around line 227, replace the hand-built label lookup in pr_created_filter (build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]) with a call to the existing workflow_label_names() from hub/core/actions/labels.py, and drop any imports that become unused.
- In src/mcp_coder/hub/core/app.py around line 267, change build_watch_engine's `sources` parameter from a ready-made sequence to a factory `Callable[[WatchScope], Sequence[FactSource]]` that the function calls with the scope it builds. Update the default path and all callers to match. In tests/hub/core/test_app_watch.py (around line 127), replace the late-bound `scopes` list workaround with a factory that receives the scope directly.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
