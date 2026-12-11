# Step 3 — Docs: the follower also writes `<file>.cursor.tmp`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Documentation only; no code or tests. One commit for this step.

## WHERE

`docs/repository-setup/claude-permissions/tool-inventory.md`, row
`tools/jenkins_watch_follow.sh` (around line 139).

## WHAT

Change "writes only a `<file>.cursor` next to the file it follows" to
"writes only `<file>.cursor` (via `<file>.cursor.tmp`) next to the file it follows".
Leave the rest of the row unchanged.

## HOW / ALGORITHM / DATA

Not applicable (one-line doc edit). If the row no longer contains
"writes only a `<file>.cursor`", write one line to `pr_info/.blocked.txt` and stop.

`docs/repository-setup/internal.md` needs no change (it does not mention the save
frequency).
