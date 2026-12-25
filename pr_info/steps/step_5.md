# Step 5 — Docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Steps 1–4 are done. Docs only; no code changes. Keep wording short and
> factual.

## WHERE

- `docs/cli-reference.md` — `prompt` section (lines ~487–488)
- `docs/configuration/config.md` — "Session Continuity" (lines ~631–655)
- `docs/architecture/architecture.md` — "Anchor the LLM subprocess to
  `project_dir`" bullet (~line 65) and "Sessions" bullet (~line 158)

## WHAT / HOW

**`docs/cli-reference.md`** (747 lines; the file-size limit is 750 — rewrite
the two bullets in place, net growth at most 2 lines):
- `--store-response` saves to `<project-dir>/.mcp-coder/responses/` (the
  current folder without `--project-dir`), for every output format.
- `--continue-session` resumes the newest stored response of the same project
  and provider; it needs an earlier `--store-response`.
- With LangChain, `--continue-session-from` accepts a stored response (id read
  from its content) or a history file (`~/.mcp_coder/sessions/langchain/<id>.json`,
  id from the name). An unknown id is an error (exit 1).
- Remove the advice "use `--continue-session` or `--session-id` instead".

**`docs/configuration/config.md`, Session Continuity**:
- Replace "resumed automatically": LangChain sessions are resumed with
  `--continue-session` after an earlier `--store-response` in the same project,
  with `--continue-session-from` or with `--session-id`.
- History file location stays as documented.
- Remove the "Claude stores history server-side" contrast.
- Remove the paragraph saying `--store-response` → `--continue-session-from`
  exits 1 under LangChain and the advice to use `--continue-session` because it
  finds files under `~/.mcp_coder/sessions/langchain/`. Keep: resuming an id
  without a history file is an error (exit 1); this also applies when the
  newest stored response points to a deleted history file.
- Keep the iCoder `/load` paragraph.

**`docs/architecture/architecture.md`**:
- "Anchor the LLM subprocess to `project_dir`": add that the response store
  follows the project too — `prompt` and iCoder write and read
  `<project_dir>/.mcp-coder/responses`, and `--continue-session` only picks a
  response of the current provider. Claude CLI session facts (probe #1134,
  CLI 2.1.236): `--resume` keeps the session id, `--fork-session` creates a new
  one; an id not found in the current folder is searched for on the whole
  machine (since CLI 2.1.223), so sessions are not tied to a folder; an unknown
  id is an error (exit 1), not a silent new session.
- "Sessions": replace "Claude keeps conversation history server-side" with a
  statement consistent with the facts above (the Claude CLI stores sessions
  itself and resumes them by id from any folder).

## DATA

None.

## TESTS

None (docs only). Slow/integration tests: none.
