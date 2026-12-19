# Step 8 — `/analyse_auto` GitHub command: Action table and comment filter

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/definition.py`
- `src/mcp_coder/workflows/analyse_issue/comments.py`
- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `src/mcp_coder/cli/commands/define_labels.py` (help text: mention `/analyse_auto` next to `/analyse`)
- New: `tests/cli/commands/test_define_labels_analyse_auto.py`
- `tests/cli/commands/test_define_labels_actions.py` (adapt the existing calls and asserts only),
  `tests/workflows/analyse_issue/test_comments.py`, `test_approval_check.py` (the `/analyse_auto` comment case)

## WHAT

```python
# definition.py
COMMAND_TARGET_LABEL_IDS: dict[str, str] = {
    "/analyse": QUEUED_LABEL_ID,
    "/analyse_auto": QUEUED_AUTO_LABEL_ID,
}
"""GitHub command -> status label ID it sets."""

# comments.py
GITHUB_COMMANDS = frozenset({"/approve", *COMMAND_TARGET_LABEL_IDS})

# define_labels_actions.py
def generate_analyse_command_yml(
    sources: Sequence[str],
    targets: Mapping[str, str],            # command -> status label name
    ignore_status_labels: Sequence[str] = (),
) -> str: ...
# write_github_actions: targets = {cmd: id_to_name[i] for cmd, i in COMMAND_TARGET_LABEL_IDS.items()}
```

Start of the script in `_ANALYSE_SCRIPT` (replaces the `!== '/analyse'` check and `const target = __TARGET__`):

```js
// The job pre-filter matches any comment containing /analyse; act only on an exact command
const targets = __TARGETS__;
const command = context.payload.comment.body.trim();
if (!Object.hasOwn(targets, command)) {
  return;
}
const target = targets[command];
```

`__TARGETS__` is replaced with `json.dumps(dict(targets))`. The rest of the script (fresh label read, ignore
labels, sources, reply) stays as it is. The job condition `contains(body, '/analyse')` covers both commands. The
Action and its filename stay the same; there is no second file. The module docstring names both commands.

## Tests first

`test_define_labels_analyse_auto.py`:

- The generated script holds the table with both commands and their bundled label names.
- It uses an exact `Object.hasOwn(targets, command)` lookup, and has no `startsWith` or `includes(command)`.
- `/analyse_auto` maps to `status-11a:issue-analysis-auto-bot`, and `/analyse` to `status-11:issue-analysis-bot`.
- The sources are the same for both commands (no 11a / 11ai among them).
- `write_github_actions(..., issue_conversation=True)` writes one `analyse-command.yml` containing both commands.

`test_define_labels_actions.py`:

- Replace `_ANALYSE_TARGET` with `_ANALYSE_TARGETS = {"/analyse": "status-11:issue-analysis-bot"}` in calls.
- `test_exact_match` asserts the `Object.hasOwn` lookup instead of the `!== '/analyse'` literal.
- The bundled-target assert (`const target = "status-11:…"`) checks the targets JSON instead.

`test_comments.py`: `/analyse_auto` (with surrounding whitespace) is not an answer; `/analyse_auto please` is.

## DATA

`COMMAND_TARGET_LABEL_IDS: dict[str, str]`; the generator signature takes `targets: Mapping[str, str]`.
