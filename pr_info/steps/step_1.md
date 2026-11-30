# Step 1 — `labels.json`: `bots_follow_up` on status-10

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`). Implement only
> this step: first the test, then the change. Run pylint, pytest (fast unit tests) and mypy
> as described in `.claude/CLAUDE.md`; all must pass. Format, then make one commit.

## WHERE

- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/labels_schema.md`
- `tests/config/test_label_config.py`

## WHAT

- `labels.json`: add `"bots_follow_up": true` to the `status-10:pr-created` entry (after
  `"category"`). No other label gets it.
- `labels_schema.md`: one row in "Per-label Fields":
  `| bots_follow_up | bool | no | Bots act after this human_action label without a status change from a human (only status-10: pr_health may move it to 81 / 91 / 99). jenkins_watch keeps watching on it. |`
- Test (append to `tests/config/test_label_config.py`, ~8 lines):

```python
def test_only_pr_created_has_bots_follow_up() -> None:
    """jenkins_watch keeps watching on these labels; only status-10 qualifies."""
    config = load_labels_config(get_labels_config_path())
    names = [l["name"] for l in config["workflow_labels"] if l.get("bots_follow_up")]
    assert names == ["status-10:pr-created"]
```

## HOW

No code reads the attribute yet (step 3 does). `validate_labels_config` and
`define_labels` ignore unknown keys — no change there.

## DATA

`bots_follow_up`: optional bool, absent = false.
