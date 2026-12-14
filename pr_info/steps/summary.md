# Summary — #1895: epic-run-operator: enforce the one-Bash-command limit, end the turn cleanly while merge-pr runs, report PR vs issue clearly

## Goal

Fix three gaps in `/epic_run`'s merge path through the `epic-run-operator` agent:

1. **Extra Bash calls ran unprompted.** The hook only allowed or abstained. An abstained `echo waiting` was
   auto-accepted as read-only → the hook now **denies** every other Bash call.
2. **The operator can't wait inside a turn.** It sent ad-hoc interim reports and once wrote a fake completion
   notice itself → it now ends its turn with exactly `waiting: <log path>`, the parent treats that as interim,
   and the exit code comes only from the real notice.
3. **"Mismatch" reports.** `merge <N>` takes the issue number, so the reported PR number differs → `merge-pr`
   prints `merged PR #<pr> for issue #<N> into <base>`, and the agent and skill say the numbers differ by
   design.

## Architectural / design changes

- **Hook decision model** (`tools/hooks/epic_run_operator_allow.py`): it changes from *allow or abstain* to
  *allow, deny or abstain*.
  - `Bash` → `ALLOW` when a merge-pr pattern matches, else `DENY`. Malformed Bash payloads are denied too.
  - Allowed MCP tools → `ALLOW`.
  - Other tools, non-dict payloads and unreadable stdin → no decision (abstain).
  - A deny is a JSON decision on stdout (`permissionDecision: "deny"` plus `permissionDecisionReason`), with
    exit 0. Never exit 2.
  - The "never blocks" design note is narrowed to "the allowed tools are never blocked".
  - The script keeps its name. The agent frontmatter, tests, CI watch list and docs reference it.
- **Operator protocol** (agent body ↔ skill):
  - background `merge-pr` call → turn ends with `waiting: <log path>`;
  - the skill answers that notification with one line and no tool calls; the task still counts as running;
  - the real `<task-notification>` resumes the operator → `read_file` on the log → final report.
- **Failure scope:** the operator's "stop and report" rule covers only the operation's own call. A denied extra
  call is not retried.
- **merge-pr result line:** `merged PR #<pr> for issue #<N> into <base>`. The `merged PR #` prefix stays, so the
  exit-code check and the agent/skill prefix matching are unchanged. The hub's `actions/merge.py` builds its own
  messages and is untouched.

KISS choices:
- `DENY` is one module constant next to `ALLOW`, with no separate reason constant.
- `decide` returns `DENY` for every Bash payload that doesn't match a merge-pr pattern, including the early
  non-dict `tool_input` branch that returns None today.
- The existing Bash test cases move from the abstain test to a deny test. The only new case is
  `_bash("echo waiting")`, the read-only command that got through in the incident.
- The skill's interim rule lives once in "Merging" → "How"; the event list only points to it.

## Files modified (none created besides these plan files)

| File | Step | Change |
|---|---|---|
| `src/mcp_coder/cli/commands/merge_pr.py` | 1 | result line; module, `_decide`, `execute_merge_pr` docstrings |
| `src/mcp_coder/cli/gh_parsers.py` | 1 | merge-pr epilog |
| `docs/configuration/config.md` | 1 | quoted result line (auto-merge / merge-pr section) |
| `tests/cli/commands/test_gh_tool_merge_pr.py` | 1 | two expected output lines |
| `tools/hooks/epic_run_operator_allow.py` | 2 | `DENY` constant, `decide`, module and `main` docstrings |
| `tests/tools/hooks/test_epic_run_operator_allow.py` | 2 | deny test (Bash cases), abstain test (non-Bash), main deny test |
| `docs/repository-setup/agent-permissions.md` | 2 | "no decision: the call prompts …" passage → deny |
| `.claude/agents/epic-run-operator.md` | 3 | `merge` operation text, "Failures" |
| `.claude/skills/epic_run/SKILL.md` | 3 | "Operator" stop rule, "Merging" → "How", "Status table" → "Event" |

## Steps

1. `merge-pr` prints the issue number in its result line.
2. The hook denies any Bash call other than the three merge-pr shapes.
3. The operator body and the `/epic_run` skill: issue-number meaning, `waiting: <log path>`, no self-written
   notice, narrowed Failures rule.

Steps 2 and 3 land in the same PR. The hook takes effect immediately, while agent and skill edits need a new
session, so running `/epic_run` sessions must restart after the merge (see the issue's "After merge").

## Not in this plan

These are the issue's "After merge" items: the live `/epic_run` verification, and the "(tested)" note in
`docs/repository-setup/claude-permissions/how-it-works.md` once the live run confirms the JSON deny.
