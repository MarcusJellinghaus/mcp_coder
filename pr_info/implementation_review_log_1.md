# review-implementation review log 1

## Round 1 — 2026-12-10

**Findings**:

`src/mcp_coder/hub/core/settings.py:193` — low — `_write_durable` catches only `PermissionError` around `os.replace`. Any other `OSError` while replacing `hub.json.bak` propagates out of `_write_file` (`settings.py:223`). The `hub.json` write is then skipped, which is new behaviour: a failed backup can now block the main save. In the synchronous `_save` path the error also reaches the `update()` caller. Catch `OSError` here and return `False`.
`src/mcp_coder/hub/core/settings.py:113` — low — `SettingsLoadProblem.text()` and `details()` fall back to the "defaults loaded; Launch bot and Launch interactive are off" wording when `kind == "restored"` and `backup_time is None`. That happens when `stat()` fails in `_load` (`settings.py:269`). The footer and log would then say the settings were reset when they were actually restored. Pick the wording from `kind` alone and leave out the time when it is unknown.
`src/mcp_coder/hub/core/settings.py:171` — low — `_write_durable` returns `bool`, but neither caller uses it (`settings.py:223`, `settings.py:226`). Return `None` and drop the "Returns" docstring (YAGNI).

**Decisions**:

tasks

- In src/mcp_coder/hub/core/settings.py `_write_durable` (around line 193), catch `OSError` instead of only `PermissionError` around `os.replace`. Log the failure and return, so a failed `hub.json.bak` backup no longer stops the main `hub.json` write in `_write_file` (around line 223) and no longer reaches `update()` callers through `_save`. Add a unit test where the backup replace raises a non-permission `OSError` and assert that `hub.json` is still written.
- In src/mcp_coder/hub/core/settings.py `SettingsLoadProblem.text()` and `details()` (around line 113), choose the wording from `kind` alone. `kind == "restored"` must always use the restored wording. Leave the time out when `backup_time` is None, for example when `stat()` fails in `_load` (around line 269). Add a test for `kind="restored"` with `backup_time=None` and assert that the text says restored, not reset.
- In src/mcp_coder/hub/core/settings.py, change `_write_durable` (around line 171) to return `None` instead of `bool`, because no caller uses the result. Update the signature and remove the 'Returns' section from its docstring. This must agree with the OSError change above: on failure, log and return without a value.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
