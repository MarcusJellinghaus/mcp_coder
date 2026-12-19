# Automated Issue Analysis

`mcp-coder analyse-issue <N>` analyses an issue, rewrites its body in the issue layout of epic [#1912](https://github.com/MarcusJellinghaus/mcp_coder/issues/1912) and hands it back to you with open questions. The layout has an upper part for you, your original text kept verbatim under "Original idea", and a lower part for the LLM. Until [#1934](https://github.com/MarcusJellinghaus/mcp_coder/issues/1934) it runs by hand only; the coordinator does not pick up `status-11`. Command options: [CLI reference](../../cli-reference.md#analyse-issue).

## Labels

| Label | Category |
|---|---|
| `status-11:issue-analysis-bot` | bot_pickup |
| `status-11i:issue-analysing` | bot_busy |
| `status-11q:issue-your-turn` | human_action |
| `status-11f:issue-analysis-failed` | human_action |
| `status-11f-timeout:issue-analysis-llm-timeout` | human_action |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | human_action |

```
01 / 01b / 11 / 11i / 11q / 11f* ──▶ status-11i (mcp-coder analyse-issue <N>)
                                         ├─ success → status-11q:issue-your-turn
                                         └─ error   → status-11f-*  (failure label)
```

From `status-11q`, answer and run the command again, or approve with `/issue_approve`.

## Actor

Tier: automated, started by hand. The command runs only when `update_issue_labels` and `post_issue_comments` are both on for the repository (`[coordinator.repos.*]` in `config.toml`, see [Configuration Guide](../../configuration/config.md)); otherwise it refuses before any LLM call.

### How a run works

1. **Start.** The issue must be open and at `status-01`, `01b`, `11`, `11i`, `11q` or a `11f*` label. Otherwise the command refuses with exit 1: no label, no comment. Then it sets `status-11i`.
2. **Input.** Python reads the body, the comments and the linked issues (parent, native blockers, `#N` references in the body; same repo, at most 5) and passes only trusted text to the LLM. A reference to a pull request is not read; the summary lists it with the linked issues that could not be read. An issue body from an untrusted author ends at `status-11f` with a short comment; nothing is rewritten.
3. **LLM.** A drafter session writes the draft; a supervisor session reviews it and returns a verdict. At most 3 review rounds; points still open after that become questions. If the upper part breaks its limits (3 sentences, 5 questions), the drafter gets two repair attempts, then the run ends at `status-11f`.
4. **Write.** Python, not the LLM, builds and writes the body: your original text goes in unchanged between the "Original idea" markers, and Python writes `### Base Branch` itself.
5. **Summary.** One comment per run: which answers were used, how many questions are left, which linked issues could not be read. A hidden marker in it records the last comment read; the next run reads only the comments after it. Then `status-11q`.

Answer by editing the body, by commenting, or both, then run the command again. The bot never deletes comments.

### Limits and side effects

- **Edited comments:** a run reads only comments posted after the last summary marker. Edits to older comments are not seen; post a new comment instead.
- **Body edited during a run:** nothing is written. The issue goes to `status-11q` with a "please run again" comment.
- **Issue closed or status changed during a run:** nothing is changed, not even on a failure.
- **Crashes and SIGTERM are not guarded:** they can still set a failure label after you closed the issue or changed its status.
- **"Label is stuck" in the hub:** a run by hand sets `status-11i` without a Jenkins build, so the hub reports the label as stuck after a few minutes. Ignore it while the command is running.
- **mcp-workspace version:** the command needs an up-to-date mcp-workspace in the tool environment. An old one fails with `AttributeError`.
- **Connection down:** an abort cannot report itself and the issue stays at `status-11i`. Run the command again once the connection is back.
- **Checkout:** the analysis reads the current checkout, not the issue's base branch. The summary says when the issue sets another base branch, and when the checkout changed during the run.

## Slash commands

| Command | Purpose | Resulting label |
|---|---|---|
| [`/check_branch_status`](../../../.claude/skills/check_branch_status/SKILL.md) | Investigate a failure label | — |
| [`/issue_approve`](../../../.claude/skills/issue_approve/SKILL.md) | Approve the analysed issue for planning | `status-02` (or `01b` with an open native blocker) |

## Failure exits

| Label | Cause | Recovery |
|---|---|---|
| `status-11f:issue-analysis-failed` | Generic error, untrusted body, layout problem (markers, base branch, limits after repairs, failed write check), no valid supervisor verdict after repairs, or an LLM turn that left no session to resume | `mcp-coder analyse-issue <N>` |
| `status-11f-timeout:issue-analysis-llm-timeout` | LLM API timeout during issue analysis | `mcp-coder analyse-issue <N>` |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | MCP server unavailable during issue analysis | `mcp-coder analyse-issue <N>` |

Do not use `mcp-coder gh-tool set-status status-11:issue-analysis-bot`: nothing picks that status up until #1934.

A failure after the write says so in its comment: the body may already be updated. Check the body before running again.
