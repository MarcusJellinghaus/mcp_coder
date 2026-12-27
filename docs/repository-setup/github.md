# GitHub Setup

GitHub-side configuration: tokens, labels, actions, CI, badges, and automated dependency management.

## GitHub Token Configuration

> **Note:** This is **user-level** configuration in your home directory, not a project file. See the [Configuration Guide](../configuration/config.md) for the full user config schema.

The workflow automation requires a GitHub token configured in your user config file.

**Config file locations:**

| Platform | Config Path |
|----------|-------------|
| **Linux/macOS** | `~/.mcp_coder/config.toml` |
| **Windows** | `%USERPROFILE%\.mcp_coder\config.toml` |

**Token configuration:**

```toml
[github]
token = "ghp_your_github_token_here"
```

**Token options** (either one works):

1. **Fine-grained PAT** (least privilege). Grant repository access to the target repos
   with these permissions:

   | Permission | Level | Needed by |
   |---|---|---|
   | Actions | Read | Workflow runs, jobs and logs: `workflow_steps/ci.py`, `workflow_steps/merge.py`, `check_branch_status`, Jenkins coordinator PR-health (`workflows/pr_health/assess.py`, `PullRequestCache.ci_status` / `branch_ci_status`), `gh-tool merge-pr` |
   | Administration | Read (optional) | `verify` only: branch protection, Dependabot / secret-scanning rows, CodeQL default setup |
   | Code scanning alerts | Read | `check_branch_status`, Jenkins coordinator PR-health (`workflows/pr_health/assess.py`), auto-merge (`merge_alerts.py`), `gh-tool merge-pr`, `/pr_comment_triage`, repo security alerts (hub footer and Security alerts dialog, coordinator log line `workflows/coordinator/repo_alerts.py`) |
   | Commit statuses | Read | Listing non-green checks when a PR is `mergeable_state=unstable` (mcp-workspace `get_non_green_checks`, via `check_branch_status`) |
   | Contents | Read and write | Write: issue branch creation via GraphQL `createLinkedBranch` (`gh-tool checkout-issue-branch`, `create_plan/prerequisites.py`) and auto-merge / `gh-tool merge-pr` (`merge.py` → PUT `/pulls/{n}/merge`); Read and write: merge-related repo settings incl. `delete_branch_on_merge` (`verify` auto-delete row); GitHub returns them only with Contents read and write. Without it, `verify` shows the row as `not accessible — token lacks Contents: Read and write`. |
   | Dependabot alerts | Read | Repo security alerts: hub footer and Security alerts dialog, coordinator log line (`workflows/coordinator/repo_alerts.py`). Without it the Dependabot kind shows as not readable |
   | Issues | Read and write | Labels create/update/delete (`define-labels`), `define-labels` initialising `status-01` on existing issues, label transitions (`set-status`, coordinator, `label_transitions.py`), the coordinator PR-health escalations (`status-71` / `81` / `91`), comments (`failure_handling.py`, `review/handoff.py`), mcp-workspace `github_issue_create` / `_edit` / `_comment` / `_set_status` / `github_subissue_*`; closing the issues of a PR merged into a non-default branch and the comment on each (`merge_check.py`: auto-merge, the hub's Merge actions, `gh-tool merge-pr`); linking the branch in `createLinkedBranch` |
   | Metadata | Read | Always on |
   | Pull requests | Read and write | `create-pr` (`workflows/create_pr/pr_ops.py`: PR creation, incl. best-effort PR assignee when `auto_review_implementation` is on), PR description edit (`pr_description.py`), coordinator PR-health reads (open PRs, `mergeable_state`, review threads), `/pr_comment_triage` (`github_review_comment_reply`, `github_review_thread_resolve`), the shared merge check of auto-merge, the hub Merge action and `gh-tool merge-pr` (`merge_check.py`: PR lookup, review threads and reviews, merge) |
   | Secret scanning alerts | Read | Repo security alerts: hub footer and Security alerts dialog, coordinator log line (`workflows/coordinator/repo_alerts.py`). Without it the secret kind shows as not readable |
   | Workflows | Read and write (conditional) | Only if auto-merge or `gh-tool merge-pr` may merge PRs that touch `.github/workflows/` (e.g. `define-labels --generate-github-actions` output, Dependabot `github-actions` bumps): GitHub rejects such an API merge without it |

   For `/epic_run` merges in sibling repos (`gh-tool merge-pr --repo`), the token must
   cover each of those repos with the same permissions: Contents write, Pull requests
   write, Issues write (closing the PR's issues after a merge into a non-default branch),
   Actions read, Code scanning alerts read, and Workflows write if the condition above
   applies. Without Code scanning alerts read there, the merge runs without the alert gate
   (warning only).

   To find the permission an endpoint needs, call it with the token and read the
   `X-Accepted-GitHub-Permissions` response header: it lists the permissions the
   endpoint requires. A named permission may not be available for fine-grained PATs
   (see the check runs limitation).

   Unconfirmed, worth testing with a least-privilege token:
   - the `createLinkedBranch` mapping (Contents + Issues write) is inferred;
   - the Workflows-write requirement for API merges of workflow-touching PRs;
   - whether the merge PUT needs Contents write.

   `verify` does not test write access, so a token can pass `verify` and still fail on
   writes.

   `verify` reads branch protection from both classic protection and rulesets.
   Classic protection needs `Administration: Read`; without it, the protection rows
   rely on rulesets alone.
   - A protection found by either source counts and shows `[OK]`.
   - A row shows "not configured" only when both sources answered.
   - If one source can't be read and the other doesn't show the protection, the row
     shows `[WARN] not verifiable` — including when classic protection shows none and
     rulesets can't be read.
   - `[WARN] not verifiable` is not an error, and the exit code is unaffected.

   Effective rules do not expose bypass actors, so "protected" does not mean "nobody
   can bypass".

   **Code scanning alerts** — without `Code scanning alerts: Read`, the coordinator's
   PR-health silently does nothing about alerts, auto-merge and `gh-tool merge-pr` merge with
   only a warning, and
   `check_branch_status` reports the alerts as not checked.

2. **Classic PAT** (simpler, broader). Use the `repo` scope (`public_repo` covers public
   repositories only). Classic scopes grant permissions in bundles, so a `repo`-scope
   token satisfies the other permission-list checks above.
   - For code-scanning alerts, add `security_events` alongside `repo`, and confirm with
     the Code scanning alerts row of `mcp-coder verify`.
   - If auto-merge or `gh-tool merge-pr` may merge PRs that touch `.github/workflows/`, add the `workflow`
     scope (`repo` doesn't include it). Unconfirmed.

**Check runs limitation:** fine-grained PATs have no Checks permission: the check-runs
endpoints are not in GitHub's fine-grained permission list. On a private repo, use a
classic PAT with `repo` scope to list check runs. `check_branch_status` lists non-green
checks only when CI passed (or is not configured) and GitHub reports the PR as
`mergeable_state=unstable`. It reads commit statuses and check runs together, so if the
check-run call fails (403 on a private repo) neither is listed and `check_branch_status`
shows
`could not list checks: token lacks permission (Commit statuses: read; fine-grained PATs cannot read check runs)`,
or `could not list checks: token rejected (401)` when the token was rejected.

**Required in the future:** not needed by mcp-coder today, or needed only in specific
setups. These are recommended for full visibility of repo problems, and are candidates
if mcp-coder starts surfacing them.

Read:

| Permission | Why |
|---|---|
| Discussions | GitHub Discussions, if the repo uses them |
| Repository security advisories | Private vulnerability reports (the `SECURITY.md` channel) |

Write:

| Permission | Why |
|---|---|
| Discussions | Posting in GitHub Discussions |
| Repository security advisories | Triage and publish vulnerability reports outside the web UI |
| Workflows | Also needed if the same token is the git push credential (local or Jenkins `github_credentials_id`): pushes changing `.github/workflows/` need it |

**How to create:** go to GitHub → Settings → Developer settings → Personal access
tokens, choose *Fine-grained tokens* or *Tokens (classic)*, then add the token to the
config file.

## Repo Security Configuration Checks

> Overview: see [quality-and-security-checks.md](quality-and-security-checks.md).

`mcp-coder verify` prints a `GITHUB SECURITY` section right after `GITHUB`, reporting
— not changing — the repo's security configuration:

```
=== GITHUB SECURITY =======================================================
  Dependabot config      [OK]   .github/dependabot.yml (pip: weekly)
  Dependabot alerts      [OK]   enabled
  Dependabot security    [WARN] disabled
  Secret scanning        [WARN] disabled
  Secret push protection [WARN] disabled
  CodeQL                 [WARN] no default setup and no CodeQL analyze workflow
  Code scanning alerts   [WARN] scope missing or Advanced Security not enabled
```

Two rows read local files:

- **Dependabot config** reads `.github/dependabot.yml` (or `.yaml`) directly; no token needed.
- **CodeQL** is `[OK]` when CodeQL default setup is configured (API, needs
  Administration: Read; lists its languages), else when a workflow step uses
  `github/codeql-action/init` or `/analyze`. `upload-sarif` doesn't count. No API access
  and no such step → `[WARN] not accessible (<reason>)`. Full rule: mcp-workspace
  [docs/verify.md](https://github.com/MarcusJellinghaus/mcp-workspace/blob/main/docs/verify.md#github-security).

Four rows are API-backed and need `Administration: Read` on the GitHub token (the same
permission already listed in the fine-grained PAT table above). The rows that read
`security_and_analysis` and lack Administration: Read show
`[WARN] not accessible (<reason>)`. The CodeQL default-setup check needs Administration: Read too.

- Dependabot alerts
- Dependabot security
- Secret scanning
- Secret push protection

Code scanning alerts is also API-backed. It needs no Administration: Read, but needs
`security_events` (Code scanning alerts: Read) and Advanced Security.

Without a token, all five API-backed rows (the four above and code scanning) show
`[WARN] not accessible (repository not accessible)`; so does CodeQL, unless a workflow
step uses `init`/`analyze`.

**Code scanning alerts** probes whether the token can read code-scanning alerts
(`GET .../code-scanning/alerts?per_page=1`). Its values name the scope and Advanced
Security:

- `[OK] scope present` — the token can read alerts.
- `[WARN] scope missing or Advanced Security not enabled` — HTTP 403.
- `[WARN] scope missing or not configured` — HTTP 404. Both are `[WARN]`; only the value
  text tells 403 from 404. A 404 means the scope is missing. It may
  also mean CodeQL is not enabled or has no analysis yet (unconfirmed). Granting the
  scope does not fix a CodeQL-off 404.
- `[WARN] not accessible (<reason>)` — rate limit, network or other error.

`check_branch_status` skips the alerts when it cannot read them, in one of two forms:
a `[skipped] alerts not checked (403)` line, or `alerts not checked: 403` inside a
clean reviews line. 403 → scope missing or Advanced Security not enabled. 404 → scope
missing; it may also mean CodeQL is not enabled or has no analysis yet (unconfirmed).

The whole section is report-only and exit-neutral: it never fails the `verify`
command. Turning features on or off happens in the GitHub web UI, not through `verify`.

## Workflow Labels Setup

### About Status Labels

MCP Coder uses **status labels** to track issues through their development lifecycle:

```
status-01:created → status-02:awaiting-planning → ... → status-10:pr-created
```

**Benefits:**

- Visual pipeline tracking in GitHub Issues
- Automated status progression with `/approve` command
- No issues lost without status tracking
- Team visibility into work progress

### Setting Up Labels

**1. Preview labels:**

```bash
mcp-coder gh-tool define-labels --dry-run  # Preview changes
```

**2. Apply labels:**

```bash
mcp-coder gh-tool define-labels            # Create/update status labels, create missing ignore labels
```

**3. Verify in GitHub:**

- Go to your repository → Issues → Labels
- Confirm status labels and the ignore labels (`Epic`, `blocked`, `wait`) exist

### Label Source

**Default label source:** `mcp_coder/config/labels.json`, deployed with the package.

See [`labels_schema.md`](https://github.com/MarcusJellinghaus/mcp_coder/blob/main/src/mcp_coder/config/labels_schema.md) for the schema.

### Issue Validation and Initialization

Issue initialization and validation are opt-in operations:

**Initialization (`--init`):**

- Assigns the `default: true` label to open issues without any status label
- Use `--dry-run` to preview which issues would be initialized

```bash
mcp-coder gh-tool define-labels --init
```

**Validation (`--validate`):**

- **Errors:** Issues with multiple status labels (requires manual fix)
- **Warnings:** Bot processes exceeding their stale timeout threshold

```bash
mcp-coder gh-tool define-labels --validate
```

**All operations (`--all`):**

Run `--init`, `--validate`, and `--generate-github-actions` together:

```bash
mcp-coder gh-tool define-labels --all
```

### Stale Timeout Configuration

Bot-busy labels in the bundled `labels.json` have timeout thresholds:

```json
{
  "internal_id": "implementing",
  "name": "status-06:implementing",
  "category": "bot_busy",
  "stale_timeout_minutes": 120
}
```

Default timeouts:

| Label | Timeout |
|-------|---------|
| status-03:planning | 15 minutes |
| status-06:implementing | 120 minutes |
| status-09:pr-creating | 30 minutes |
| status-11i:issue-analysing | 30 minutes |
| status-11ai:issue-analysing-auto | 30 minutes |
| status-14i:plan-reviewing | 30 minutes |
| status-17i:code-reviewing | 120 minutes |
| status-72:fixing-merge-conflict | 60 minutes (LLM rebase; two CI waits with `auto_merge`) |

The `auto_merge` alert wait adds up to ≈ 10 minutes across two merge attempts, so `09` can take ≈ 45 minutes in the worst case and `72` can exceed its 30; the stale warning is accepted.

The `status-11i` / `11ai` / `14i` / `17i` labels are the in-progress states for the optional automated workflows (enabled via `issue_conversation` / `auto_review_plan` / `auto_review_implementation`; `11i` / `11ai` also by `analyse-issue` run by hand).

## Base Branch Support for Issues

### Overview

Issues can specify a base branch to start work from a branch other than the repository default. This is useful for:

- **Hotfixes**: Starting from a release branch
- **Feature chains**: Building on existing feature work
- **Release preparation**: Working from release branches

### Issue Body Format

Add a `### Base Branch` section to your issue body:

```markdown
### Base Branch

feature/existing-work

### Description

The actual issue content...
```

### Parsing Rules

- **Case-insensitive**: `Base Branch`, `base branch`, `BASE BRANCH` all work
- **Any heading level**: `#`, `##`, `###` all work
- **Single line only**: a multi-line value is rejected on write by mcp-workspace; otherwise it is ignored (see [Trust and Validation](#trust-and-validation))
- **Valid git ref name**: see [Trust and Validation](#trust-and-validation)
- **Whitespace trimmed**: Leading/trailing whitespace is ignored
- **Empty = fallback**: if the section is empty, missing, untrusted or malformed, the fallback in [Trust and Validation](#trust-and-validation) applies

### Trust and Validation

The section is honoured only when the issue body is trusted:

- **Trusted body**: the author is trusted (`OWNER`, `MEMBER`, `COLLABORATOR`, or listed in `[github] trusted_commenters`), **or** the last body editor is the token user or listed in `trusted_commenters`. Full rule: mcp-workspace README, [Commenter trust](https://github.com/MarcusJellinghaus/mcp-workspace#commenter-trust); config key: [GitHub configuration](https://github.com/MarcusJellinghaus/mcp-workspace#github-configuration).
  - Editor trust has no role check: a collaborator editing a stranger's issue does not make it trusted unless they are in `trusted_commenters`.
  - If the untrusted author edits the body again, they become the last editor and the section is ignored again.
- **Untrusted → ignored entirely**: no value, no error, no Review Gate block. Tool output does not mention it; only a log line records it.
- **Ref-name rule**: the value must be a valid git ref name ([`git check-ref-format`](https://git-scm.com/docs/git-check-ref-format)): no spaces or control characters; no `..`, `~`, `^`, `:`, `?`, `*`, `[`, `\`, `@{` or `//`; no leading `-` or `.`; no trailing `.`, `/` or `.lock`.
- **Malformed** (multiple lines or an invalid ref name) in a trusted issue: mcp_coder commands ignore it silently, as if it were untrusted. Only mcp-workspace tools report it: the `check_branch_status` MALFORMED line / Review Gate, and `get_base_branch`.
- **Workflows**: GitHub Actions that change labels apply the same trusted set; see [Label-Changing Workflows Must Gate on Author Trust](#label-changing-workflows-must-gate-on-author-trust).
- **Whole body**: the same rule decides whether automated workflows run on the issue at all; see [Issue body trust](#issue-body-trust).

**Fallback** when there is no usable section (missing, empty, untrusted or malformed):

- **Base branch detection** — `gh-tool get-base-branch`, `rebase`, the implement workflow's rebase step, `fix-conflict`, `git-tool`, create-pr, review — falls through to the open PR's base → git merge-base → default branch. For `mcp-coder rebase`, a result other than `main`/`master` needs `--base-branch`. This guard does not apply to automated callers (review, fix-conflict): they pass the detected base explicitly to the LLM rebase.
- **Branch creation** — `create-plan`, `gh-tool checkout-issue-branch` — starts from the default branch.

### Validation

The base branch is validated at branch creation time:

- If the branch doesn't exist, branch creation fails with a clear error
- The `/issue_analyse` command will warn if the specified branch doesn't exist
- mcp-workspace's `github_issue_create` / `github_issue_edit` reject a multi-line or invalid ref-name value on write (unless the server runs with `--no-enforce-base-branch-format`)

create-plan, create-pr, `mcp-coder rebase` and the implement workflow's rebase step all check that the base branch exists on origin and report a clear error — except the implement step, which only warns and skips the rebase.

### Epic Branches

An epic is delivered on its own branch (e.g. `epic/multi-language`), merged to main last.

1. Create and push the epic branch from main: `git checkout -b epic/<name> origin/main`, then `git push -u origin epic/<name>`.
2. Add `### Base Branch` with `epic/<name>` to each sub-issue. create-plan, implement, `mcp-coder rebase`, review and create-pr then use it without flags — provided the sub-issue body is trusted (written by a trusted author, or last edited by the token user or an allowlisted login; see [Trust and Validation](#trust-and-validation)).
3. Sub-PRs target and merge into the epic branch. GitHub closes issues only on merges to the default branch, so a sub-PR merged by mcp-coder (auto-merge, the hub's Merge actions, `gh-tool merge-pr`) closes the issues its body names with a closing keyword (same repository only) and comments on each, which releases the issues they block. After a merge with GitHub's own merge button, or a failed close (log warning ending in `close it by hand`), close the sub-issue by hand. Issues outside the epic that need its work are blocked by the epic, never by a sub-issue: a sub-issue closes when its work reaches the epic branch, not `main`.
4. Finish by opening the epic-to-main PR: `/epic_run` offers it at the end of a run on the epic branch (rebase onto `main`, checks, PR); otherwise open it manually — `mcp-coder create-pr` does not apply, since the epic branch has no issue number. Its body names the epic with `Closes #<epic>` plus any sub-issue still open (`Closes owner/repo#N` for other repos). If the epic is dropped before it reaches `main`, reopen its closed sub-issues by hand.
5. Multi-repo epics: a base branch is resolved in the sub-issue's own repo, so create one epic branch per repo, ideally with the same name, and one final PR per repo. Only the last final PR names the epic; the others name only their repo's sub-issues still open — the epic stays open until every repo's part is on `main`.
6. Rebasing the epic branch onto main rewrites its history. Rebase each open sub-branch onto the new tip manually: `git rebase --onto <new-epic-tip> <old-epic-tip>`.

### Backward Compatibility

Existing issues without a `### Base Branch` section — or whose section is ignored because the body is untrusted or the value is malformed — fall back as described in [Trust and Validation](#trust-and-validation): detection falls back to the PR base, merge-base or default branch, and branch creation uses the repository's default branch (typically `main` or `master`).

### Example Issues

**Issue with base branch:**

```markdown
### Base Branch

release/2.0

### Description

Fix critical bug in release 2.0

### Acceptance Criteria

- Bug is fixed
- Tests pass
```

**Issue without base branch (uses default):**

```markdown
### Description

Add new feature to main branch

### Acceptance Criteria

- Feature works
- Tests pass
```

## Issue body trust

An issue body is LLM input with tool access. mcp-coder feeds it to an LLM only when the body is trusted.

### Rule

The body is trusted when the author is trusted (`OWNER`, `MEMBER`, `COLLABORATOR`, or listed in `[github] trusted_commenters`), **or** the last body editor is the token user or listed in `trusted_commenters`. Editor trust has no role check. Full rule: mcp-workspace README, [Commenter trust](https://github.com/MarcusJellinghaus/mcp-workspace#commenter-trust).

A failed trust lookup is handled like an untrusted body.

### Behaviour

| Consumer | Untrusted body |
|---|---|
| `coordinator run` | Skips the issue for every workflow, including `fix-conflict` and `fix-ci`. One INFO summary per repo; no comment, no label change. |
| `vscodeclaude launch` / restart | Opens a review-only session: a fixed prompt that tells Claude not to read the issue; banner and status file without title and `Branch:` line. |
| `vscodeclaude status` | Marks the "Create and start" row `(untrusted body: review-only)`. |
| `create-plan` | Logs a warning and runs. |
| `analyse-issue` | Sets `status-11f:issue-analysis-failed` with a comment; nothing is passed to the LLM. |

### Accepting an external issue

A maintainer accepts an issue by editing its body, which makes them the last editor. This works only if the maintainer is the token user the coordinator runs with, or is listed in `trusted_commenters`.

- A machine or Jenkins token user that differs from the maintainer breaks this flow: list the maintainer in `trusted_commenters`.
- Collaborator status of the editor does not help.
- **Jenkins token user**: the `create-plan` and `analyse-issue` jobs run with their own credentials, so their trust verdict can differ from the coordinator's. List the maintainer in `trusted_commenters` on both machines.
- **`/analyse`** on a stranger's issue sets `status-11`, but the coordinator keeps skipping it until the body is accepted.
- **Bots and machine authors** (`github-actions[bot]`, `dependabot[bot]`) at a `bot_pickup` status are no longer dispatched unless listed in `trusted_commenters`. This is a behaviour change.

### Limitations

- The title is not vetted, nor the branch name derived from it. A stranger can change the title after acceptance.
- Time of check vs time of use: the Jenkins job re-reads the issue live.
- If the untrusted author edits the body again, it becomes untrusted again.
- Restart: if regenerating the session files fails with a non-rate-limit error, the old spec is reused. `tasks.json` (`runOn: folderOpen`) re-runs the stored spec on a manual reopen. Trust is recomputed only on a coordinator-driven launch or restart.
- `github_issue_view` fences by *author* trust only, so an accepted body may still be fenced (fails safe).
- Review-only protection ends once the user asks the agent to read the issue (e.g. `/issue_analyse`).

### Cost

Trust results are never cached.

- Untrusted issues keep their label. The trust lookup runs only for issues reached while their executor job is free (repos of a busy job are not fetched), so an untrusted issue costs at most one lookup and one summary entry per coordinator run.
- A `/approve`d or `/analyse`d untrusted issue is explained only in the coordinator log.
- `vscodeclaude status` makes one lookup per launchable row whose author is not trusted.

**Stale cache:** a cached issue without `author_association`, written by a maintainer and never edited, stays skipped until the next full refresh (`cache_refresh_minutes`) or `--force-refresh`. A maintainer edit fixes it at once.

## GitHub Actions Setup

### Required Actions

> **Tip:** You can generate these workflow files automatically:
> ```bash
> mcp-coder gh-tool define-labels --generate-github-actions
> ```
> This writes `label-new-issues.yml` and `approve-command.yml` to `.github/workflows/` based on the bundled labels.

> Existing repositories: re-run `mcp-coder gh-tool define-labels --generate-github-actions` to pick up the `/approve` trust gate, `permissions: {}` and the pinned action.

Alternatively, set up these two workflows manually:

#### 1. Auto-Label New Issues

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

**Purpose:** Automatically adds `status-01:created` label to new issues.

#### 2. Approve Command Handler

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

**Purpose:** Handles `/approve` comments to promote issues through workflow stages.

### Optional: `/analyse` Command

With `issue_conversation = true` for the repo, `define-labels --generate-github-actions` also writes `analyse-command.yml`: a trusted `/analyse` comment moves the issue to `status-11:issue-analysis-bot` for coordinator pickup, `/analyse_auto` to `status-11a:issue-analysis-auto-bot`. Repositories that already have the Action: re-run `define-labels --generate-github-actions` and deploy the new labels. See [Automated issue analysis](../processes-prompts/processes/11-automated-issue-analysis.md).

### Label-Changing Workflows Must Gate on Author Trust

Any workflow that changes labels on behalf of a comment or event author must gate on `author_association` (`OWNER`, `MEMBER`, `COLLABORATOR`), e.g.:

`if: contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)`

**Why:** GitHub restricts label edits to users with triage access or higher, but a workflow runs with `GITHUB_TOKEN` write access and bypasses that restriction. Without the gate, any GitHub user could move an issue through the bot pipeline. The generated `approve-command.yml` and `analyse-command.yml` apply this gate.

### Installing Actions

```bash
# 1. Create directories
mkdir -p .github/workflows

# 2. Add workflow files (copy YAML content above)

# 3. Commit and push
git add .github/workflows/
git commit -m "Add GitHub Actions for issue workflow automation"
git push
```

**Verify in GitHub:** Go to repository → Actions tab → Confirm workflows appear.

## Code Quality CI

> Overview: see [quality-and-security-checks.md](quality-and-security-checks.md).

> **Customize (`.github/workflows/ci.yml`):** Python version, package name, and test paths.

Add comprehensive CI checks to your GitHub Actions workflow.

> **Note:** The example below uses Python tools (ruff, pytest, mypy, etc.). For Python-specific matrix details, see [python.md](python.md#ci-workflow-for-python).

### CI Workflow Example

Create `.github/workflows/ci.yml`:

```yaml
# Simplified template. mcp-coder's own .github/workflows/ci.yml splits checks by event (push vs PR).
name: CI

on:
  push:
    branches: ["*"]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        check:
          - {name: "ruff", cmd: "ruff version && ruff check src tests tools"}
          - {name: "ruff-format", cmd: "ruff version && ruff format --check src tests tools"}
          - {name: "pylint", cmd: "pylint ./src ./tests ./tools"}
          - {name: "mypy", cmd: "mypy --strict src tests tools"}
          - {name: "import-linter", cmd: "lint-imports"}
          - {name: "vulture", cmd: "vulture src tests vulture_whitelist.py --min-confidence 60"}
    name: ${{ matrix.check.name }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.11"
      - run: pip install -e ".[dev]"
      - run: ${{ matrix.check.cmd }}

  tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.11"
      - run: pip install -e ".[dev]"
      - run: pytest

  # Architecture checks (PR only)
  architecture:
    runs-on: ubuntu-latest
    if: github.event_name == 'pull_request'
    strategy:
      fail-fast: false
      matrix:
        check:
          - {name: "tach", cmd: "tach check"}
          - {name: "deptry", cmd: "deptry src"}
    name: ${{ matrix.check.name }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0
        with:
          python-version: "3.11"
      - run: pip install -e ".[dev]"
      - run: ${{ matrix.check.cmd }}
```

### Monitor CI Results

Use [`mcp-coder check branch-status`](../cli-reference.md) to monitor CI pipeline results and get comprehensive feedback on code quality checks.

## README Badges

The README shows CI, PyPI, Python, license, static tool badges, a live coverage badge, OpenSSF
Scorecard and CodeQL. Only the coverage badge needs setup.

### Coverage badge

The `coverage` job in `ci.yml` writes the combined coverage total to a public gist on every push to
`main`; shields.io renders it from the gist's raw URL. The write step is `continue-on-error`, so a
broken token never fails CI — the badge just stops updating.

One-time setup (repo owner):

- **Gist:** one public gist shared by all repos, one file per repo named `<repo>-coverage.json`
  (here `mcp_coder-coverage.json`). Placeholder content:
  `{"schemaVersion": 1, "label": "coverage", "message": "pending", "color": "lightgrey"}`
- **Token:** fine-grained PAT with account permission **Gists: read and write** only; repository
  access "Public repositories" (read-only — the minimum GitHub offers); no expiration.
- **Repo secret** `BADGE_GIST_TOKEN` = the PAT. **Repo variable** `BADGE_GIST_ID` = the gist ID.

Rotation: replace the PAT and update `BADGE_GIST_TOKEN` if the token leaks. If it is ever replaced
by an expiring token, the badge silently stops updating on expiry.

> **Copying `ci.yml` to another repo:** rename `filename:` in the `Update coverage badge` step to
> that repo's own `<repo>-coverage.json`. The gist is shared — an unrenamed copy overwrites
> `mcp_coder`'s badge.

### Scorecard and CodeQL badges

`.github/workflows/scorecard.yml` needs no secrets: it publishes results for the Scorecard badge and
uploads SARIF to code scanning. The CodeQL badge reflects CodeQL default setup (no workflow file).

## Automated Dependency Management

- **Purpose:** Security updates and dependency monitoring
- **Documentation:** [Dependabot documentation](https://docs.github.com/en/code-security/dependabot)
- **Reference:** See `.github/dependabot.yml` in this repository
