"""GitHub Action workflow file generation for define-labels.

This module handles generating and writing GitHub Action workflow files
(label-new-issues.yml and approve-command.yml) based on labels config.
"""

import json
import logging
import textwrap
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from mcp_coder.config.label_config import (
    get_ignore_status_label_names,
    get_promotions,
)
from mcp_coder.utils.text_io import write_repo_text

logger = logging.getLogger(__name__)

_GITHUB_SCRIPT_REF = (
    "actions/github-script@3a2844b7e9c422d3c10d287c895573f7108da1b3 # v9.0.0"
)

# Plain JavaScript for the /approve github-script step. __PROMOTIONS__ is
# replaced with a one-line JSON object, __IGNORE_STATUS__ with a one-line JSON
# list of lower-cased label names; raw string so JS escapes pass through.
_APPROVE_SCRIPT = r"""const comment = context.payload.comment.body.trim();

// Only process if comment is exactly /approve
if (comment !== '/approve') {
  return;
}

const { owner, repo } = context.repo;
const issue = context.payload.issue;
const labels = issue.labels.map(l => l.name);

// current status -> { to: promotes_to, whenBlocked: promotes_to_when_blocked }
const promotions = __PROMOTIONS__;

const say = body => github.rest.issues.createComment({ owner, repo, issue_number: issue.number, body });

// Labels whose issues' status label is ignored; compared ignoring case
const ignoreStatus = __IGNORE_STATUS__;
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
"""


def generate_label_new_issues_yml(default_label_name: str) -> str:
    """Return the YAML content for label-new-issues.yml.

    Args:
        default_label_name: The label name from the default: true entry.

    Returns:
        Complete YAML file content as string.
    """
    return f"""name: Label New Issues

on:
  issues:
    types: [opened]

permissions: {{}}

jobs:
  add-label:
    runs-on: ubuntu-latest
    permissions:
      issues: write
    steps:
      - name: Add status label
        uses: {_GITHUB_SCRIPT_REF}
        with:
          script: |
            github.rest.issues.addLabels({{
              owner: context.repo.owner,
              repo: context.repo.repo,
              issue_number: context.issue.number,
              labels: ['{default_label_name}']
            }});
"""


def generate_approve_command_yml(
    promotions: list[tuple[str, str, str | None]],
    ignore_status_labels: Sequence[str] = (),
) -> str:
    """Return the YAML content for approve-command.yml.

    Args:
        promotions: (current_label, promotes_to, promotes_to_when_blocked)
                   tuples from get_promotions().
        ignore_status_labels: Names of labels whose issues' status label is
            ignored; /approve refuses such an issue.

    Returns:
        Complete YAML file content as string.
    """
    promotions_json = json.dumps(
        {
            current: {"to": target, "whenBlocked": when_blocked}
            for current, target, when_blocked in promotions
        }
    )
    ignore_status_json = json.dumps([name.lower() for name in ignore_status_labels])
    script = _APPROVE_SCRIPT.replace("__PROMOTIONS__", promotions_json).replace(
        "__IGNORE_STATUS__", ignore_status_json
    )

    header = f"""name: Approve Command

on:
  issue_comment:
    types: [created]

permissions: {{}}

jobs:
  handle-approve:
    runs-on: ubuntu-latest
    # Only run on issues (not PRs), when comment contains /approve, and only for trusted commenters (OWNER/MEMBER/COLLABORATOR); untrusted -> skipped silently
    if: github.event.issue.pull_request == null && contains(github.event.comment.body, '/approve') && contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)
    permissions:
      issues: write
    steps:
      - name: Handle approve command
        uses: {_GITHUB_SCRIPT_REF}
        with:
          script: |
"""
    return header + textwrap.indent(script, " " * 12)


def build_promotions(
    labels_config: dict[str, Any],
) -> list[tuple[str, str, str | None]]:
    """Build promotion paths from the promotes_to fields.

    Args:
        labels_config: Loaded labels config.

    Returns:
        (source, promotes_to, promotes_to_when_blocked or None) tuples.
    """
    return get_promotions(labels_config)


def write_github_actions(
    project_dir: Path,
    labels_config: dict[str, Any],
    dry_run: bool = False,
) -> list[str]:
    """Write GitHub Action workflow files.

    Args:
        project_dir: Project root directory.
        labels_config: Loaded labels config.
        dry_run: If True, log what would be written without writing.

    Returns:
        List of file paths that were (or would be) written.
    """
    default_label = next(
        label["name"]
        for label in labels_config["workflow_labels"]
        if label.get("default")
    )
    promotions = build_promotions(labels_config)
    workflows_dir = project_dir / ".github" / "workflows"

    files_to_write = {
        workflows_dir / "label-new-issues.yml": generate_label_new_issues_yml(
            default_label
        ),
        workflows_dir / "approve-command.yml": generate_approve_command_yml(
            promotions, get_ignore_status_label_names(labels_config)
        ),
    }

    if dry_run:
        for path in files_to_write:
            logger.info("Would write: %s", path)
        return [str(p) for p in files_to_write]

    workflows_dir.mkdir(parents=True, exist_ok=True)
    for path, content in files_to_write.items():
        if path.exists():
            logger.warning("Overwriting: %s", path)
        write_repo_text(path, content)
    return [str(p) for p in files_to_write]
