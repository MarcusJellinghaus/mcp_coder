# Label Setup Guide

## Introduction

The mcp-coder development workflow uses **status labels** to track issues through their lifecycle. These labels (`status-01:created` through `status-10:pr-created`) provide visibility into where each issue stands in the development pipeline.

**Why status labels matter:**
- Issues are visible in the workflow pipeline
- The `/approve` command can transition issues to the next status
- No issues get lost without a status label
- Team members can quickly see work-in-progress

## Prerequisites

### GitHub Token Configuration

The `gh-tool define-labels` command requires a GitHub token configured in your user config file:

| Platform | Config Location |
|----------|-----------------|
| Linux/macOS | `~/.mcp_coder/config.toml` |
| Windows | `%USERPROFILE%\.mcp_coder\config.toml` |

Add your GitHub token to the config file:

```toml
[github]
token = "ghp_your_github_token_here"
```

For the permissions the token needs, see [GitHub Token Configuration](../repository-setup/github.md#github-token-configuration).

## Label Configuration

The workflow labels come from the bundled `labels.json` that ships with mcp-coder. For the
fields of a label (`default`, `promotes_to`, `failure`, categories, timeouts), see
[`labels_schema.md`](../../src/mcp_coder/config/labels_schema.md).

## Ignore labels

| Label | Meaning |
|-------|---------|
| `Epic` | Parent of sub-issues; cannot be implemented by itself. Its status label is ignored. |
| `blocked` | Blocked, e.g. by another issue |
| `wait` | Parked on purpose until the label is removed |

Issues with any of these labels (in any case, e.g. `Blocked`) are not processed by the
coordinator, PR-health checks, issue-stats or vscodeclaude.

An issue with an open native GitHub "blocked by" link is skipped the same way; the skip ends by
itself when the blocker closes, also across repos. A just-added link can be missed for a while
(issue-cache search lag), while a label change is seen at once, so the `blocked` label stays the
reliable guard. Exception: issues at `status-11:issue-analysis-bot` / `status-11i:issue-analysing` /
`status-11a:issue-analysis-auto-bot` / `status-11ai:issue-analysing-auto` are analysed despite open native blockers (the ignore labels still skip them). vscodeclaude keeps an existing session for a natively blocked issue
(`Blocked (dependency)`) instead of deleting it.

Create-only sync covers the ignore labels and the `hub_labels` entries (e.g. `pinned`, the label that pins an issue in the hub):
`define-labels` creates the missing ones and never updates or deletes an existing one; a
difference in color, description or name case is logged at INFO.

## Using the define-labels Command

### Basic Usage

```bash
# Preview changes (recommended first step)
mcp-coder gh-tool define-labels --dry-run

# Apply labels to repository
mcp-coder gh-tool define-labels
```

### Command Options

| Option | Description |
|--------|-------------|
| `--project-dir PATH` | Specify project directory (default: current directory) |
| `--dry-run` | Preview changes without applying them |
| `--init` | Assign the default label to open issues without a status label |
| `--validate` | Check all open issues for errors and warnings |
| `--generate-github-actions` | Write `label-new-issues.yml` and `approve-command.yml` to `.github/workflows/`, plus `analyse-command.yml` when `issue_conversation` is on |
| `--all` | Enable all optional operations (`--init --validate --generate-github-actions`) |

### Examples

```bash
# Preview what labels will be created
mcp-coder gh-tool define-labels --dry-run

# Apply labels and initialize issues without status
mcp-coder gh-tool define-labels --init

# Validate issues for errors/warnings
mcp-coder gh-tool define-labels --validate

# Generate GitHub Actions workflow files from config
mcp-coder gh-tool define-labels --generate-github-actions

# Run all optional operations
mcp-coder gh-tool define-labels --all

# Apply labels to a specific project
mcp-coder gh-tool define-labels --project-dir /path/to/project
```

### Output

The command shows:
- Labels that will be created (new)
- Labels that will be updated (color or description changed)
- Labels that already exist and are unchanged

It ends with a summary:

```text
Summary:
  Labels synced: Created=N, Updated=N, Deleted=N, Unchanged=N
  Create-only labels: Created=N, Unchanged=N, Differs=N
```

## GitHub Actions Setup

To automate label management, set up these GitHub Actions in your repository.

> **Tip:** You can generate these workflow files automatically from the bundled labels:
> ```bash
> mcp-coder gh-tool define-labels --generate-github-actions
> ```
> This writes `label-new-issues.yml` and `approve-command.yml` to `.github/workflows/` based on the `default` and `promotes_to` fields in the bundled labels.
> With `issue_conversation = true` for the repo in this machine's `config.toml`, it also writes `analyse-command.yml` (the [`/analyse` and `/analyse_auto` GitHub commands](../processes-prompts/processes/11-automated-issue-analysis.md)). With the flag off, an existing `analyse-command.yml` is left alone and a note is printed; without the file, a line says that `/analyse` is not set up.

> Existing repositories: re-run `mcp-coder gh-tool define-labels --generate-github-actions` to pick up the `/approve` trust gate, `permissions: {}` and the pinned action.

### Auto-Label New Issues

Create `.github/workflows/label-new-issues.yml`:

```yaml
name: Label New Issues

on:
  issues:
    types: [opened]

permissions: {}

jobs:
  add-label:
    runs-on: ubuntu-latest
    permissions:
      issues: write
    steps:
      - name: Add status label
        uses: actions/github-script@3a2844b7e9c422d3c10d287c895573f7108da1b3 # v9.0.0
        with:
          script: |
            github.rest.issues.addLabels({
              owner: context.repo.owner,
              repo: context.repo.repo,
              issue_number: context.issue.number,
              labels: ['status-01:created']
            });
```

This automatically labels new issues with `status-01:created`.

### Approve Command Handler

Create `.github/workflows/approve-command.yml`:

```yaml
name: Approve Command

on:
  issue_comment:
    types: [created]

permissions: {}

jobs:
  handle-approve:
    runs-on: ubuntu-latest
    # Only run on issues (not PRs), when comment contains /approve, and only for trusted commenters (OWNER/MEMBER/COLLABORATOR); untrusted -> skipped silently
    if: github.event.issue.pull_request == null && contains(github.event.comment.body, '/approve') && contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)
    permissions:
      issues: write
    steps:
      - name: Handle approve command
        uses: actions/github-script@3a2844b7e9c422d3c10d287c895573f7108da1b3 # v9.0.0
        with:
          script: |
            const comment = context.payload.comment.body.trim();

            // Only process if comment is exactly /approve
            if (comment !== '/approve') {
              return;
            }

            const { owner, repo } = context.repo;
            const issue = context.payload.issue;
            const labels = issue.labels.map(l => l.name);

            // current status -> { to: promotes_to, whenBlocked: promotes_to_when_blocked }
            const promotions = {"status-01:created": {"to": "status-02:awaiting-planning", "whenBlocked": "status-01b:analysed-awaiting-blocker"}, "status-01b:analysed-awaiting-blocker": {"to": "status-02:awaiting-planning", "whenBlocked": "status-01b:analysed-awaiting-blocker"}, "status-04:plan-review": {"to": "status-05:plan-ready", "whenBlocked": null}, "status-07:code-review": {"to": "status-08:ready-pr", "whenBlocked": null}, "status-11q:issue-your-turn": {"to": "status-02:awaiting-planning", "whenBlocked": "status-01b:analysed-awaiting-blocker"}};

            const say = body => github.rest.issues.createComment({ owner, repo, issue_number: issue.number, body });

            // Labels whose issues' status label is ignored; compared ignoring case
            const ignoreStatus = ["epic"];
            const replaced = labels.find(l => ignoreStatus.includes(l.toLowerCase()));
            if (replaced) {
              await say(`⚠️ Not promoted: label ${replaced} replaces the status`);
              return;
            }

            const current = Object.keys(promotions).find(status => labels.includes(status));
            if (!current) {
              const allowed = Object.keys(promotions).map(status => `- \`${status}\``).join('\n');
              const statuses = labels.filter(l => l.startsWith('status-')).join(', ') || 'none';
              await say(`⚠️ Cannot promote issue. The issue must have one of these statuses:\n${allowed}\n\nCurrent labels: ${statuses}`);
              return;
            }

            const { to, whenBlocked } = promotions[current];
            let openBlockers = 0;
            if (whenBlocked) {
              try {
                const { data } = await github.rest.issues.get({ owner, repo, issue_number: issue.number });
                // Open count includes blockers the token cannot read
                openBlockers = data.issue_dependencies_summary?.blocked_by ?? 0;
              } catch (error) {
                core.warning(`Blocker check failed, promoting to ${to}: ${error.message}`);
              }
            }

            let target = to;
            let blockers = '';
            if (openBlockers > 0) {
              target = whenBlocked;
              // The endpoint has no state filter; it lists only blockers the token can read
              let refs = [];
              let listError = null;
              try {
                const response = await github.request(
                  'GET /repos/{owner}/{repo}/issues/{issue_number}/dependencies/blocked_by',
                  { owner, repo, issue_number: issue.number, per_page: 100 }
                );
                refs = response.data;
              } catch (error) {
                listError = error.message;
                core.warning(`Listing blockers failed: ${listError}`);
              }
              const here = `${owner}/${repo}`.toLowerCase();
              const names = refs.filter(ref => ref.state === 'open').map(ref => {
                const fullName = ref.repository_url.split('/repos/')[1];
                return fullName.toLowerCase() === here ? `#${ref.number}` : `${fullName}#${ref.number}`;
              });
              if (names.length) {
                blockers = `blocked by ${names.join(', ')}`;
              } else if (listError) {
                blockers = `blocked by ${openBlockers} issue(s) (blocker check failed: ${listError})`;
              } else {
                blockers = `blocked by ${openBlockers} issue(s) the token cannot read`;
              }
            }

            if (target === current) {
              await say(`⏸️ Not promoted: \`${current}\` is still ${blockers}.`);
              return;
            }

            await github.rest.issues.removeLabel({ owner, repo, issue_number: issue.number, name: current })
              .catch(() => {}); // Ignore errors if label doesn't exist
            await github.rest.issues.addLabels({ owner, repo, issue_number: issue.number, labels: [target] });

            if (openBlockers > 0) {
              await say(`⏸️ Parked at \`${target}\`: ${blockers}, re-analysis once it is merged.`);
            } else {
              await say(`✅ Status promoted to \`${target}\` (from \`${current}\`).`);
            }
```

This handles `/approve` comments to promote issues through the workflow.

## Label Reference

The default workflow uses these status labels:

| Label | Description |
|-------|-------------|
| `status-01:created` | Fresh issue, may need refinement |
| `status-01b:analysed-awaiting-blocker` | Analysed and approved; `/approve` parks it here while a native blocked-by issue is still open |
| `status-02:awaiting-planning` | Refined, ready for planning pickup |
| `status-03:planning` | Plan being drafted (in progress) |
| `status-04:plan-review` | Plan available for review |
| `status-05:plan-ready` | Plan approved, ready to code |
| `status-06:implementing` | Code being written (in progress) |
| `status-07:code-review` | Implementation complete, needs review |
| `status-08:ready-pr` | Approved for pull request creation |
| `status-09:pr-creating` | Pull request being created (in progress) |
| `status-10:pr-created` | PR created, awaiting merge |

### PR-Health Labels

After a PR is created (`status-10:pr-created`), the Jenkins coordinator checks it on every run while the executor job has capacity and moves the issue to one of these labels when it needs attention. They are always active — no config flag. Conflicts are checked before CI, CI before code-scanning alerts, alerts before review comments.

| Label | Description |
|-------|-------------|
| `status-71:merge-conflict` | PR no longer mergeable; picked up by the bot for `fix-conflict` |
| `status-72:fixing-merge-conflict` | Rebase in progress to resolve merge conflict (auto/in-progress) |
| `status-73:merge-conflict-failed` | The rebase job died without finishing (crash watchdog) — needs a human |
| `status-74:pr-merge-conflict` | fix-conflict could not get the PR mergeable (the LLM rebase failed, checks could not run or still fail after the LLM rebase, the PR is still conflicting, or no open or merged PR) — needs a human |
| `status-81:failing-ci` | PR's CI is failing; picked up by the bot for `fix-ci` |
| `status-82:fixing-ci` | CI auto-fix loop in progress (auto/in-progress) |
| `status-83:ci-fix-failed` | The CI-fix job crashed (crash watchdog) — needs a human |
| `status-84:pr-ci-failed` | Fix attempts exhausted, LLM timeout / MCP unavailable, or branch moved during the CI fix (see the comment's Category line) — needs a human. Branch moved: check the new commit on the branch, then set `status-10:pr-created` |
| `status-91:pr-review-comments` | Outstanding review feedback (unresolved thread, untriaged changes-requested review, new PR comment; ❌-first-line comments ignored; trusted authors on trusted-author PRs only) or open code-scanning alerts (trusted-author PRs only) — human triage via `/pr_comment_triage` |
| `status-99:merged` | PR squash-merged by `auto_merge`, or by `/epic_run` after [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr); also set by `fix-conflict` when the PR was merged during its run (display-only) |
| `status-99f:merge-failed` | `auto_merge` could not merge (refused, error, failed rebase, failed alert check) — needs a human via `/check_branch_status` |

Successful automated fixes return the issue to `status-10:pr-created`, or — with [`auto_merge`](../configuration/config.md#auto-merge) on — to `status-99` / `status-99f`. Like the other bot labels, `71`/`81` wait unprocessed if Jenkins is not configured for the repo.

### Optional Automated Review Labels

These labels are used only when automated review is enabled via `auto_review_plan` / `auto_review_implementation` (see [Configuration Guide](../configuration/config.md)). With the flags off (default) they go unused.

| Label | Description |
|-------|-------------|
| `status-14:plan-review-bot` | Plan ready for automated review pickup |
| `status-14i:plan-reviewing` | Plan being reviewed (auto/in-progress) |
| `status-17:code-review-bot` | Implementation ready for automated review pickup |
| `status-17i:code-reviewing` | Implementation being reviewed (auto/in-progress) |

Automated review can also emit fine-grained failure labels (`status-14f-*` for plan review, `status-17f-*` for code review). See [Automated plan review](../processes-prompts/processes/14-automated-plan-review.md) and [Automated code review](../processes-prompts/processes/17-automated-code-review.md) for the full lists and recovery steps.

### Issue Analysis Labels

The `status-11*` labels are deployed in every repository. They are used when
`issue_conversation` is on for the repo (the `/analyse` and `/analyse_auto` GitHub commands and
coordinator pickup, see [Configuration Guide](../configuration/config.md)) or when you run
`mcp-coder analyse-issue` by hand.

| Label | Description |
|-------|-------------|
| `status-11:issue-analysis-bot` | Issue queued for automated issue analysis |
| `status-11a:issue-analysis-auto-bot` | Issue queued for automated issue analysis with auto-approval |
| `status-11i:issue-analysing` | Issue being analysed (auto/in-progress) |
| `status-11ai:issue-analysing-auto` | Issue being analysed, approved if no questions remain (auto/in-progress) |
| `status-11q:issue-your-turn` | Issue analysed: open questions or a draft await the author |
| `status-11f*` | Automated issue analysis failed (`11f`, `11f-timeout`, `11f-mcp`) |

See [Automated issue analysis](../processes-prompts/processes/11-automated-issue-analysis.md) for the flow and recovery steps.

The complete, authoritative label set (colors, categories, timeouts) is defined in [`config/labels.json`](../../src/mcp_coder/config/labels.json).

## Verification

After setup, verify everything works:

1. Run `mcp-coder gh-tool define-labels --dry-run` to confirm labels are configured
2. Create a test issue in your repository
3. Verify the issue automatically receives the `status-01:created` label
4. Comment `/approve` on the issue to test status promotion

## See Also

- [Development Process](../processes-prompts/development-process.md) - Complete workflow documentation
- [Configuration Guide](../configuration/config.md) - General configuration options
