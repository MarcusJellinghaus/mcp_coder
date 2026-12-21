"""GitHub Action workflow file generation for define-labels.

This module handles generating and writing GitHub Action workflow files
(label-new-issues.yml and approve-command.yml, plus analyse-command.yml for
the /analyse and /analyse_auto commands when issue_conversation is on for the
repository) based on labels config.
"""

import json
import logging
import textwrap
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from mcp_coder.config.label_config import (
    build_label_lookups,
    get_ignore_status_label_names,
    get_promotions,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.utils.text_io import write_repo_text
from mcp_coder.workflows.analyse_issue.definition import (
    COMMAND_SOURCE_LABEL_IDS,
    COMMAND_TARGET_LABEL_IDS,
)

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

# Plain JavaScript for the /analyse and /analyse_auto github-script step.
# __TARGETS__ is replaced with a one-line JSON object mapping each command to
# the status that queues its analysis, __SOURCES__ with a one-line JSON list of
# accepted status names, __IGNORE_STATUS__ with a one-line JSON list of
# lower-cased label names; raw string so JS escapes pass through.
_ANALYSE_SCRIPT = r"""// The job pre-filter matches any comment containing /analyse; act only on an exact command
const targets = __TARGETS__;
const command = context.payload.comment.body.trim();
if (!Object.hasOwn(targets, command)) {
  return;
}
const target = targets[command];

const { owner, repo } = context.repo;
const issueNumber = context.payload.issue.number;

// Statuses both commands accept
const sources = __SOURCES__;

const say = body => github.rest.issues.createComment({ owner, repo, issue_number: issueNumber, body });

// Read the labels fresh; the event copy can be stale and leave two status labels
const { data } = await github.rest.issues.get({ owner, repo, issue_number: issueNumber });
const labels = data.labels.map(l => (typeof l === 'string' ? l : l.name));

// Labels whose issues' status label is ignored; compared ignoring case
const ignoreStatus = __IGNORE_STATUS__;
const replaced = labels.find(l => ignoreStatus.includes(l.toLowerCase()));
if (replaced) {
  await say(`⚠️ Not started: label ${replaced} replaces the status`);
  return;
}

const current = sources.find(status => labels.includes(status));
if (!current) {
  const allowed = sources.map(status => `- \`${status}\``).join('\n');
  const statuses = labels.filter(l => l.startsWith('status-')).join(', ') || 'none';
  await say(`⚠️ Cannot start the analysis. The issue must have one of these statuses:\n${allowed}\n\nCurrent labels: ${statuses}`);
  return;
}

await github.rest.issues.removeLabel({ owner, repo, issue_number: issueNumber, name: current })
  .catch(() => {}); // Ignore errors if label doesn't exist
await github.rest.issues.addLabels({ owner, repo, issue_number: issueNumber, labels: [target] });

await say(`✅ Status set to \`${target}\` (from \`${current}\`).`);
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
    return _command_yml(
        "Approve Command",
        "handle-approve",
        "/approve",
        "Handle approve command",
        script,
    )


def generate_analyse_command_yml(
    sources: Sequence[str],
    targets: Mapping[str, str],
    ignore_status_labels: Sequence[str] = (),
) -> str:
    """Return the YAML content for analyse-command.yml.

    One Action handles every command in ``targets``; the script acts only on
    a comment that is exactly one of its keys.

    Args:
        sources: Status label names the commands accept, in order.
        targets: Command -> status label name that queues the issue for the
            analysis bot.
        ignore_status_labels: Names of labels whose issues' status label is
            ignored; the commands refuse such an issue.

    Returns:
        Complete YAML file content as string.
    """
    script = (
        _ANALYSE_SCRIPT.replace("__TARGETS__", json.dumps(dict(targets)))
        .replace("__SOURCES__", json.dumps(list(sources)))
        .replace(
            "__IGNORE_STATUS__",
            json.dumps([name.lower() for name in ignore_status_labels]),
        )
    )
    return _command_yml(
        "Analyse Command",
        "handle-analyse",
        "/analyse",
        "Handle analyse command",
        script,
    )


def _command_yml(name: str, job: str, command: str, step: str, script: str) -> str:
    """Return a comment-command workflow: header (trigger, gate) plus script.

    The job runs only on issues (not PRs), when the comment contains
    ``command``, and only for OWNER/MEMBER/COLLABORATOR commenters; the
    script itself must check for the exact command.

    Args:
        name: Workflow name.
        job: Job id.
        command: Comment command, e.g. ``/approve``.
        step: Name of the github-script step.
        script: JavaScript source of the step.

    Returns:
        Complete YAML file content as string.
    """
    header = f"""name: {name}

on:
  issue_comment:
    types: [created]

permissions: {{}}

jobs:
  {job}:
    runs-on: ubuntu-latest
    # Only run on issues (not PRs), when comment contains {command}, and only for trusted commenters (OWNER/MEMBER/COLLABORATOR); untrusted -> skipped silently
    if: github.event.issue.pull_request == null && contains(github.event.comment.body, '{command}') && contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)
    permissions:
      issues: write
    steps:
      - name: {step}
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
    issue_conversation: bool = False,
) -> list[str]:
    """Write GitHub Action workflow files.

    analyse-command.yml is written only with ``issue_conversation``; the
    Action can't read the user config, so the generator decides. With the
    flag off, an existing analyse-command.yml is left alone and a note is
    logged; without the file, a line says that /analyse is not set up.

    Args:
        project_dir: Project root directory.
        labels_config: Loaded labels config.
        dry_run: If True, log what would be written without writing.
        issue_conversation: Whether issue_conversation is on for the repo.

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

    analyse = workflows_dir / "analyse-command.yml"
    if issue_conversation:
        id_to_name = build_label_lookups(labels_config)["id_to_name"]
        files_to_write[analyse] = generate_analyse_command_yml(
            [id_to_name[i] for i in COMMAND_SOURCE_LABEL_IDS],
            {cmd: id_to_name[i] for cmd, i in COMMAND_TARGET_LABEL_IDS.items()},
            get_ignore_status_label_names(labels_config),
        )
    elif analyse.exists():
        logger.log(
            OUTPUT,
            "%s left unchanged: issue_conversation is not on for this repository "
            "in this machine's config. Delete it if you switched the feature off.",
            analyse,
        )
    else:
        logger.log(
            OUTPUT,
            "/analyse is not set up: issue_conversation is not on for this "
            "repository in this machine's config.",
        )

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
