# Automated Issue Analysis

`mcp-coder analyse-issue <N>` analyses an issue, rewrites its body in the issue layout of epic [#1912](https://github.com/MarcusJellinghaus/mcp_coder/issues/1912) and hands it back to you with open questions. The layout has an upper part for you, your original text kept verbatim under "Original idea", and a lower part for the LLM. Command options: [CLI reference](../../cli-reference.md#analyse-issue).

Comment `/analyse` on the issue (repository owner, member or collaborator; the whole comment, nothing else) to start it. The GitHub Action accepts it from `status-01`, `01b`, `11q` and the `11f*` labels and sets `status-11:issue-analysis-bot`; the coordinator then runs `analyse-issue` on Jenkins. Any other status gets a short reply. `Epic` is refused; `blocked` / `wait` get the label and wait. This needs `issue_conversation = true` in `[coordinator.repos.<name>]` (default off), read where the coordinator or hub and `define-labels` run, not on the executor ([Configuration Guide](../../configuration/config.md)). GitHub commands vs. slash commands: [Issue Discussion](01-issue-discussion.md#github-commands).

`/analyse_auto` runs the same analysis and approves the issue by itself when no questions remain; see [`/analyse_auto`](#analyse_auto).

**Run again:** flag on → comment `/analyse` (or `/analyse_auto`), or `mcp-coder gh-tool set-status status-11:issue-analysis-bot --issue <N>` (auto: `status-11a:issue-analysis-auto-bot`); flag off → `mcp-coder analyse-issue <N>` (auto: `--auto-approve`).

## Labels

| Label | Category |
|---|---|
| `status-11:issue-analysis-bot` | bot_pickup |
| `status-11a:issue-analysis-auto-bot` | bot_pickup |
| `status-11i:issue-analysing` | bot_busy |
| `status-11ai:issue-analysing-auto` | bot_busy |
| `status-11q:issue-your-turn` | human_action |
| `status-11f:issue-analysis-failed` | human_action |
| `status-11f-timeout:issue-analysis-llm-timeout` | human_action |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | human_action |

```
/analyse      (01 / 01b / 11q / 11f*) ──▶ status-11  ──▶ coordinator ──┐
                                                                       ▼
01 / 01b / 11 / 11i / 11a / 11ai / 11q / 11f* ──▶ status-11i (mcp-coder analyse-issue <N>)
                                         ├─ success → status-11q:issue-your-turn
                                         └─ error   → status-11f-*  (failure label)

/analyse_auto (01 / 01b / 11q / 11f*) ──▶ status-11a ──▶ coordinator ──┐
                                                                       ▼
01 / 01b / 11 / 11i / 11a / 11ai / 11q / 11f* ──▶ status-11ai (mcp-coder analyse-issue <N> --auto-approve)
                                         ├─ approved → status-02 (open blocker: status-01b)
                                         ├─ not approved → status-11q:issue-your-turn
                                         └─ error   → status-11f-*  (failure label)
```

From `status-11q`, answer and run again (see **Run again** above), or approve with `/issue_approve` or `/approve`.

## Actor

Tier: automated, started by `/analyse` or `/analyse_auto` (flag on) or by hand. The command runs only when `update_issue_labels` and `post_issue_comments` are both on for the repository (`[coordinator.repos.*]` in `config.toml`, see [Configuration Guide](../../configuration/config.md)); otherwise it refuses before any LLM call.

### How a run works

1. **Start.** The issue must be open and at `status-01`, `01b`, `11`, `11i`, `11q` or a `11f*` label. Otherwise the command refuses with exit 1: no label, no comment. Then it sets `status-11i`.
2. **Input.** Python reads the body, the comments and the linked issues (parent, native blockers, `#N` references in the body; same repo, at most 5) and passes only trusted text to the LLM. A reference to a pull request is not read; the summary lists it with the linked issues that could not be read. A reference to a missing issue is not read either; the summary lists it there too, and it does not mark the build UNSTABLE. An issue body from an untrusted author ends at `status-11f` with a short comment; nothing is rewritten.
3. **LLM.** A drafter session writes the draft; a supervisor session reviews it and returns a verdict. At most 3 review rounds; points still open after that become questions. If the upper part breaks its limits (3 sentences, 5 questions), the drafter gets two repair attempts, then the run ends at `status-11f`. The LLM writes issues of other repos as `owner/repo#N`, which is not read as a linked issue. It ignores a linked issue that is unrelated because the text means another repo. Both sessions run with the GitHub issue/PR tools blocked, see [Blocked GitHub tools](#blocked-github-tools).
4. **Write.** Python, not the LLM, builds and writes the body: your original text goes in unchanged between the "Original idea" markers, and Python writes `### Base Branch` itself.
5. **Summary.** One comment per run: which answers were used, how many questions are left, which linked issues could not be read. A hidden marker in it records the last comment read; the next run reads only the comments after it. Then `status-11q`.

Answer by editing the body, by commenting, or both, then run again (see **Run again** above). The bot never deletes comments; a comment that is only a GitHub command (`/analyse`, `/analyse_auto`, `/approve`) is not read as an answer.

### Blocked GitHub tools

The drafter and supervisor sessions see only the GitHub text mcp-coder passes to them: the `mcp-workspace` issue/PR tools (read and write) and `check_branch_status` are removed from both, with every provider. `github_label_list` and `get_reference_projects` stay callable.

- **Not airtight:** Python run by the session could still reach GitHub.
- **langchain:** git write tools stay callable.
- **Server name:** a server not named `mcp-workspace` is not protected.
- **Copilot:** `.claude/settings.local.json` needs at least one other exact MCP entry in `permissions.allow`, i.e. one that is not a blocked tool, and no wildcard entry that covers a blocked tool. Otherwise the run fails, and the run log says why.

### Limits and side effects

- **Edited comments:** a run reads only comments posted after the last summary marker. Edits to older comments are not seen; post a new comment instead.
- **Body edited during a run:** nothing is written. The issue goes to `status-11q` with a "please run again" comment.
- **Issue closed or status changed during a run:** nothing is changed, not even on a failure.
- **Crashes and SIGTERM are not guarded:** they can still set a failure label after you closed the issue or changed its status.
- **"Label is stuck" in the hub:** applies to runs by hand. Such a run sets `status-11i` without a Jenkins build, so the hub reports the label as stuck after a few minutes. Ignore it while the command is running.
- **mcp-workspace version:** the command needs an mcp-workspace with `find_issue` in the tool environment (release 0.1.14 does not have it). An older one fails with `AttributeError`.
- **Connection down:** an abort cannot report itself and the issue stays at `status-11i`. Run again once the connection is back (see **Run again** above).
- **Stuck at `status-11i`:** `/analyse` refuses it, since a second run could start next to a live one. Use `mcp-coder gh-tool set-status status-11:issue-analysis-bot --issue <N>` (flag on) or `mcp-coder analyse-issue <N>`. Stuck at `11ai`: `set-status status-11a:issue-analysis-auto-bot`, or `analyse-issue <N> --auto-approve`.
- **`status-11f` without a comment:** a refused start (missing repo section, `update_issue_labels` or `post_issue_comments` off, failed issue read) or a dead job. Look in the Jenkins log.
- **Flag off, issue at `status-11`:** the coordinator skips it and logs a warning. Move it back with `mcp-coder gh-tool set-status status-01:created --issue <N>`, or run `mcp-coder analyse-issue <N>`.
- **Native blockers:** issues at `status-11` / `11i` / `11a` / `11ai` are analysed despite open blockers; approval afterwards still goes to `01b`. Ignore labels still skip.
- **Strangers' issues:** an issue from an untrusted author stays ignored after `/analyse` until the token user or a login in `trusted_commenters` edits the body. Coordinator and executor can use different tokens: list the maintainer in `trusted_commenters` on both.
- **Token switch:** switching between a run by hand and a Jenkins run with another token makes the job read earlier comments again (harmless).
- **Checkout:** the analysis reads the current checkout, not the issue's base branch; a Jenkins run checks out `main`, also for an issue with another base branch. The summary says when the issue sets another base branch, and when the checkout changed during the run.

## `/analyse_auto`

`/analyse_auto` runs the same analysis as `/analyse`, from the same statuses (`01`, `01b`, `11q`, `11f*`) and with the same flag (`issue_conversation`). It has its own statuses: `status-11a:issue-analysis-auto-bot` (queued) and `status-11ai:issue-analysing-auto` (running; the coordinator runs `analyse-issue-auto`, i.e. `analyse-issue <N> --auto-approve`). Both modes share `11q` and the `11f*` labels.

**Approval.** After a successful write, the bot moves the issue to `status-02:awaiting-planning`, or parks it at `status-01b:analysed-awaiting-blocker` with an open native blocker, only when all of these hold:

1. the supervisor's last verdict was `dismiss`;
2. `## Open questions` is exactly `None.`;
3. a second comment read finds the same new answers (no new or edited answer during the run);
4. the title did not change during the run;
5. the issue carries no Epic label;
6. the blocker state could be read;
7. the issue author is trusted;
8. the checkout did not change during the run and could be checked, and the issue sets no other base branch.

Otherwise the issue ends at `status-11q`, and the summary comment names the first condition that failed. When approved, the summary says so and lists open blockers if parked. If the status changed during the run (closed, another status, a second status label), no label is set and the summary has no approval line.

**Behaviour to know:**

- **Questions end the mode.** The bot never answers its own questions. After a round with questions the issue is at `11q`; the mode is not kept. Choose `/analyse` or `/analyse_auto` again when you run again.
- **Parked at `01b`:** the bot does not pick the issue up again when the blocker closes; move it on yourself, e.g. with `/approve`.
- **Own base branch:** never approved automatically on Jenkins, since the job checks out `main` (condition 8).
- **Edited comments:** edits to comments older than the last summary marker stay unseen between two runs, as for `/analyse`.
- **Race:** GitHub has no atomic check-and-set. The status check uses the issue read back after the write; `apply_final_label` then clears the status labels without reading again, and retries after 30 s without reading again either. A status change in that window can be overwritten.
- **`wait` / `blocked` added during the run** don't change the target label.

**Before you rely on it:** compare the bot's results with your own judgement on real issues first, as for `auto_review_plan`. This is advice only: one flag covers both commands. Results of `/analyse` count as evidence, since the analysis is the same.

## Slash commands

| Command | Purpose | Resulting label |
|---|---|---|
| [`/check_branch_status`](../../../.claude/skills/check_branch_status/SKILL.md) | Investigate a failure label | — |
| [`/issue_approve`](../../../.claude/skills/issue_approve/SKILL.md) | Approve the analysed issue for planning | `status-02` (or `01b` with an open native blocker) |

GitHub commands: `/analyse` (start or rerun the analysis), `/analyse_auto` (the same, approved automatically when no questions remain), `/approve` (approve) — see [Issue Discussion](01-issue-discussion.md#github-commands).

## Failure exits

| Label | Cause | Recovery |
|---|---|---|
| `status-11f:issue-analysis-failed` | Generic error, untrusted body, layout problem (markers, base branch, limits after repairs, failed write check), no valid supervisor verdict after repairs, or an LLM turn that left no session to resume | Run again (see **Run again** above) |
| `status-11f-timeout:issue-analysis-llm-timeout` | LLM API timeout during issue analysis | Run again (see **Run again** above) |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | MCP server unavailable during issue analysis | Run again (see **Run again** above) |

With the flag off, nothing picks up `status-11`: don't set it by hand; a coordinator skips such an issue (see **Flag off** above).

A failure after the write says so in its comment: the body may already be updated. Check the body before running again.
