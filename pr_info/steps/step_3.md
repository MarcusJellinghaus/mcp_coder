# Step 3 — Label rule in the helper

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement only
> this step in `tools/jenkins_watch_labels.py`: tests first, then the functions. Pure
> functions, no I/O except `load_labels()`. Run pylint, pytest (fast unit tests) and mypy as
> described in `.claude/CLAUDE.md`; all must pass. Format, then make one commit.

## WHERE

- `tools/jenkins_watch_labels.py`
- `tests/tools/test_jenkins_watch_labels.py`

## WHAT

```python
from typing import Any, NamedTuple
from mcp_coder.config.label_config import (
    get_ignore_label_names, get_labels_config_path, load_labels_config,
)

KEEP_WATCHING = frozenset({"bot_pickup", "bot_busy"})


class Labels(NamedTuple):
    """labels.json, as the watcher needs it."""
    workflow: dict[str, dict[str, Any]]  # label name -> raw workflow_labels entry
    ignore: dict[str, str]               # lower-cased ignore-label name -> configured name


def load_labels() -> Labels: ...
def status_labels(names: list[str]) -> list[str]: ...          # names starting with "status-"
def ignore_labels(labels: Labels, names: list[str]) -> list[str]: ...  # as on the issue
def decide(labels: Labels, status: list[str], closed: bool = False,
           ignored: list[str] | None = None) -> tuple[str | None, str]: ...
def next_commands(labels: Labels, status: list[str], ignored: list[str] | None = None
                  ) -> str | None: ...
def timeout_result(labels: Labels, label: str) -> str: ...
```

## ALGORITHM

`decide` (order from the issue; returns `(None, detail)` = keep watching):

```
if closed: return "done", "closed"
if ignored: return "your-turn", f"{','.join(status) or 'none'} ({','.join(ignored)})"
merged = [s for s in status if entry(s).get("internal_id") == "merged"]
if merged: return "done", merged[0]
if len(status) != 1: return "your-turn", ",".join(status) or "none"
e = entry(status[0])            # {} for an unknown status-* label -> your-turn
if e.get("category") in KEEP_WATCHING or e.get("bots_follow_up"): return None, status[0]
return "your-turn", status[0]
```

(`entry(s)` = `labels.workflow.get(s, {})`. The caller decides when an empty `status`
counts — after two reads, step 6.)

`next_commands`: only when `len(status) == 1` and no `ignored`;
`", ".join(entry.get("vscodeclaude", {}).get("commands", []))`, `None` when empty.

`timeout_result`: `"stuck"` if the label's category is in `KEEP_WATCHING`, else
`"your-turn"` (status-10 with `bots_follow_up`).

`load_labels`: `config = load_labels_config(get_labels_config_path())`;
`workflow = {l["name"]: l for l in config["workflow_labels"]}`;
`ignore = {n.lower(): n for n in get_ignore_label_names(config)}`.

`ignore_labels`: `[n for n in names if n.lower() in labels.ignore]`.

## Tests (real bundled labels.json via `load_labels()`)

- 07 → `("your-turn", "status-07:code-review")`; `next_commands` →
  `"/implementation_review_supervisor"`; 01 → `"/issue_analyse, /discuss"`
- 06, 02 → `(None, ...)`; 10 → `(None, "status-10:pr-created")`, `next_commands` → None
- 91 → your-turn; a failure label (`status-06f:implementing-failed`) → your-turn;
  `status-55:unknown` → your-turn
- `status-99:merged` → `("done", "status-99:merged")`; `closed=True` → `("done", "closed")`
- `ignore_labels(labels, ["blocked"])` and `["Blocked"]` match; `decide` with
  `ignored=["Blocked"]` on 06 → `("your-turn", "status-06:implementing (Blocked)")`;
  no status + `["blocked"]` → `("your-turn", "none (blocked)")`; `next_commands` → None
- two status labels → `("your-turn", "status-04:plan-review,status-07:code-review")`
- empty status, nothing else → `("your-turn", "none")`
- `status_labels(["bug", "status-07:code-review"]) == ["status-07:code-review"]`
- `timeout_result`: 02, 06 → `"stuck"`; 10 → `"your-turn"`

## DATA

`decide` → `(result name or None, detail)`; detail goes after the name on the `RESULT:` line.
