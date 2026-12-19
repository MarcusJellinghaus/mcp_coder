# Automated Issue Analysis

`mcp-coder analyse-issue <N>` analyses an issue, rewrites its body in the issue layout of epic [#1912](https://github.com/MarcusJellinghaus/mcp_coder/issues/1912) and hands it back to you with open questions. The layout has an upper part for you, your original text kept verbatim under "Original idea", and a lower part for the LLM. Command options: [CLI reference](../../cli-reference.md#analyse-issue).

Comment `/analyse` on the issue (repository owner, member or collaborator; the whole comment, nothing else) to start it. The GitHub Action accepts it from `status-01`, `01b`, `11q` and the `11f*` labels and sets `status-11:issue-analysis-bot`; the coordinator then runs `analyse-issue` on Jenkins. Any other status gets a short reply. `Epic` is refused; `blocked` / `wait` get the label and wait. This needs `issue_conversation = true` in `[coordinator.repos.<name>]` (default off), read where the coordinator or hub and `define-labels` run, not on the executor ([Configuration Guide](../../configuration/config.md)). GitHub commands vs. slash commands: [Issue Discussion](01-issue-discussion.md#github-commands).

**Run again:** flag on → comment `/analyse` or `mcp-coder gh-tool set-status status-11:issue-analysis-bot --issue <N>`; flag off → `mcp-coder analyse-issue <N>`.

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
/analyse (01 / 01b / 11q / 11f*) ──▶ status-11 ──▶ coordinator ──┐
                                                                 ▼
01 / 01b / 11 / 11i / 11q / 11f* ──▶ status-11i (mcp-coder analyse-issue <N>)
                                         ├─ success → status-11q:issue-your-turn
                                         └─ error   → status-11f-*  (failure label)
```

From `status-11q`, answer and run again (see **Run again** above), or approve with `/issue_approve` or `/approve`.

## Actor

Tier: automated, started by `/analyse` (flag on) or by hand. The command runs only when `update_issue_labels` and `post_issue_comments` are both on for the repository (`[coordinator.repos.*]` in `config.toml`, see [Configuration Guide](../../configuration/config.md)); otherwise it refuses before any LLM call.

### How a run works

1. **Start.** The issue must be open and at `status-01`, `01b`, `11`, `11i`, `11q` or a `11f*` label. Otherwise the command refuses with exit 1: no label, no comment. Then it sets `status-11i`.
2. **Input.** Python reads the body, the comments and the linked issues (parent, native blockers, `#N` references in the body; same repo, at most 5) and passes only trusted text to the LLM. A reference to a pull request is not read; the summary lists it with the linked issues that could not be read. An issue body from an untrusted author ends at `status-11f` with a short comment; nothing is rewritten.
3. **LLM.** A drafter session writes the draft; a supervisor session reviews it and returns a verdict. At most 3 review rounds; points still open after that become questions. If the upper part breaks its limits (3 sentences, 5 questions), the drafter gets two repair attempts, then the run ends at `status-11f`.
4. **Write.** Python, not the LLM, builds and writes the body: your original text goes in unchanged between the "Original idea" markers, and Python writes `### Base Branch` itself.
5. **Summary.** One comment per run: which answers were used, how many questions are left, which linked issues could not be read. A hidden marker in it records the last comment read; the next run reads only the comments after it. Then `status-11q`.

Answer by editing the body, by commenting, or both, then run again (see **Run again** above). The bot never deletes comments; a comment that is only a GitHub command (`/analyse`, `/approve`) is not read as an answer.

### Limits and side effects

- **Edited comments:** a run reads only comments posted after the last summary marker. Edits to older comments are not seen; post a new comment instead.
- **Body edited during a run:** nothing is written. The issue goes to `status-11q` with a "please run again" comment.
- **Issue closed or status changed during a run:** nothing is changed, not even on a failure.
- **Crashes and SIGTERM are not guarded:** they can still set a failure label after you closed the issue or changed its status.
- **"Label is stuck" in the hub:** applies to runs by hand. Such a run sets `status-11i` without a Jenkins build, so the hub reports the label as stuck after a few minutes. Ignore it while the command is running.
- **mcp-workspace version:** the command needs an up-to-date mcp-workspace in the tool environment. An old one fails with `AttributeError`.
- **Connection down:** an abort cannot report itself and the issue stays at `status-11i`. Run again once the connection is back (see **Run again** above).
- **Stuck at `status-11i`:** `/analyse` refuses it, since a second run could start next to a live one. Use `mcp-coder gh-tool set-status status-11:issue-analysis-bot --issue <N>` (flag on) or `mcp-coder analyse-issue <N>`.
- **`status-11f` without a comment:** a refused start (missing repo section, `update_issue_labels` or `post_issue_comments` off, failed issue read) or a dead job. Look in the Jenkins log.
- **Flag off, issue at `status-11`:** the coordinator skips it and logs a warning. Move it back with `mcp-coder gh-tool set-status status-01:created --issue <N>`, or run `mcp-coder analyse-issue <N>`.
- **Native blockers:** issues at `status-11` / `11i` are analysed despite open blockers; approval afterwards still goes to `01b`. Ignore labels still skip.
- **Strangers' issues:** an issue from an untrusted author stays ignored after `/analyse` until the token user or a login in `trusted_commenters` edits the body. Coordinator and executor can use different tokens: list the maintainer in `trusted_commenters` on both.
- **Token switch:** switching between a run by hand and a Jenkins run with another token makes the job read earlier comments again (harmless).
- **Checkout:** the analysis reads the current checkout, not the issue's base branch; a Jenkins run checks out `main`, also for an issue with another base branch. The summary says when the issue sets another base branch, and when the checkout changed during the run.

## Slash commands

| Command | Purpose | Resulting label |
|---|---|---|
| [`/check_branch_status`](../../../.claude/skills/check_branch_status/SKILL.md) | Investigate a failure label | — |
| [`/issue_approve`](../../../.claude/skills/issue_approve/SKILL.md) | Approve the analysed issue for planning | `status-02` (or `01b` with an open native blocker) |

GitHub commands: `/analyse` (start or rerun the analysis), `/approve` (approve) — see [Issue Discussion](01-issue-discussion.md#github-commands).

## Failure exits

| Label | Cause | Recovery |
|---|---|---|
| `status-11f:issue-analysis-failed` | Generic error, untrusted body, layout problem (markers, base branch, limits after repairs, failed write check), no valid supervisor verdict after repairs, or an LLM turn that left no session to resume | Run again (see **Run again** above) |
| `status-11f-timeout:issue-analysis-llm-timeout` | LLM API timeout during issue analysis | Run again (see **Run again** above) |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | MCP server unavailable during issue analysis | Run again (see **Run again** above) |

With the flag off, nothing picks up `status-11`: don't set it by hand; a coordinator skips such an issue (see **Flag off** above).

A failure after the write says so in its comment: the body may already be updated. Check the body before running again.
