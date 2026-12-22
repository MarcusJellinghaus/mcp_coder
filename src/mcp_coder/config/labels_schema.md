# labels.json Schema Reference

## Top-level Structure

```json
{
  "workflow_labels": [ ... ],
  "ignore_labels": [{"name": ..., "color": ..., "description": ..., "epic": ..., "ignore_status": ...}, ...],
  "hub_labels": [{"name": ..., "color": ..., "description": ..., "pinned": ...}, ...]
}
```

## Loading

`config/label_config.py` is the only reader of this file. `load_label_catalogue()` reads it
once per process and returns a read-only `LabelCatalogue`. A file that breaks any rule
(missing or mistyped field, unknown category, duplicate name or internal id, bad promotion
target, …) fails to load as a whole with `ValueError`; nothing is skipped or guessed. Tests
build their own catalogue from a dict with `catalogue_from_config`.

## Per-label Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `internal_id` | string | yes | Short identifier used in code |
| `name` | string | yes | GitHub label name (e.g. `status-01:created`) |
| `color` | string | yes | Hex color without `#` |
| `description` | string | yes | Human-readable description |
| `category` | string | yes | One of: `human_action`, `bot_pickup`, `bot_busy` |
| `stale_timeout_minutes` | int | no | Timeout for `bot_busy` labels |
| `default` | bool | no | Exactly one label must have `"default": true`. Used as the initial label for new issues. |
| `promotes_to` | string | no | Target label name of `/approve` (`/issue_approve`, the Action). Must name an existing, non-failure workflow label. |
| `promotes_to_when_blocked` | string | no | Target instead of `promotes_to` when the issue has an open native "blocked by" link. Requires `promotes_to`; may name its own label; labels sharing a `promotes_to` must share this value. |
| `failure` | bool | no | Marks failure state labels. `promotes_to` / `promotes_to_when_blocked` cannot target failure labels. |
| `attention` | string | no | Hub row attention: `yellow` (keep an eye on it; the bot is fixing it), `red` (needs a human, a process covers it), `dark_red` (no process, look). Absent = no attention from the label. Not sent to GitHub. |
| `flow` | int | no | Position in the workflow; the hub's Status column sorts by it, ties by the name prefix. Only `failure` labels may share a value (one value per failure family, after its step). Labels without it sort after all labels with one. Not sent to GitHub. |
| `vscodeclaude` | object | no | Present only on `human_action` labels |
| `bots_follow_up` | bool | no | Bots act after this `human_action` label without a status change from a human (only status-10: pr_health may move it to 81 / 91 / 99). jenkins_watch keeps watching on it. |

## `vscodeclaude` Block

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `emoji` | string | yes | Display emoji for the stage |
| `display_name` | string | yes | Human-readable stage name |
| `stage_short` | string | yes | Short stage key |
| `commands` | list[str] | no | Slash commands to run in order. Absent = display-only (no session). |
| `requires_branch` | bool | no | A session starts or restarts only when the issue has a linked branch. |
| `color` | string | no | Colour word (e.g. `red`). Validated, not read by code. |

### `commands` field behavior

- **Absent** — label is display-only, no VSCode Claude session is started (e.g. `pr-created`).
- **1 command** — single-command flow: `"commands": ["/implementation_review_supervisor"]`
- **2 commands** — initial + followup flow: `"commands": ["/issue_analyse", "/discuss"]`

### Example

```json
{
  "internal_id": "created",
  "name": "status-01:created",
  "color": "10b981",
  "description": "Fresh issue, may need refinement",
  "category": "human_action",
  "vscodeclaude": {
    "emoji": "📝",
    "display_name": "ISSUE ANALYSIS",
    "stage_short": "new",
    "commands": ["/issue_analyse", "/discuss"]
  }
}
```

## Ignore-label Fields

Issues carrying an ignore label are skipped by mcp-coder. Names match ignoring case.
Issues with an open native GitHub "blocked by" link are skipped the same way.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | GitHub label name, unique ignoring case, ≤ 50 chars |
| `color` | string | yes | Hex color without `#` |
| `description` | string | yes | Human-readable description, ≤ 100 chars |
| `epic` | bool | no | Marks an epic label (`Epic`). Does not change the hold. |
| `ignore_status` | bool | no | The issue's status-* label is ignored: never shown, never acted on, never removed (Epic). |

## Hub-label Fields

Display markers for the hub; neither workflow labels nor ignore labels. Names match
ignoring case. `define-labels` creates them when missing and never changes an existing one.

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | yes | GitHub label name, unique ignoring case, ≤ 50 chars |
| `color` | string | yes | Hex color without `#` |
| `description` | string | yes | Human-readable description, ≤ 100 chars |
| `pinned` | bool | no | Issues carrying it are listed in the hub even when not active, in the Pinned & starred group when it is on. |
