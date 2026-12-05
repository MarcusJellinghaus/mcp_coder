"""GitHub Action workflow file generation for define-labels.

This module handles generating and writing GitHub Action workflow files
(label-new-issues.yml and approve-command.yml) based on labels config.
"""

import logging
from pathlib import Path
from typing import Any

from mcp_coder.config.label_config import get_promotions
from mcp_coder.utils.text_io import write_repo_text

logger = logging.getLogger(__name__)

_GITHUB_SCRIPT_REF = (
    "actions/github-script@3a2844b7e9c422d3c10d287c895573f7108da1b3 # v9.0.0"
)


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
) -> str:
    """Return the YAML content for approve-command.yml.

    Args:
        promotions: (current_label, promotes_to, promotes_to_when_blocked)
                   tuples from get_promotions().

    Returns:
        Complete YAML file content as string.
    """
    # Build the promotions object for the JavaScript
    promotion_lines = []
    for current, target, _ in promotions:
        promotion_lines.append(f"              '{current}': '{target}',")
    promotions_block = "\n".join(promotion_lines)

    # Build the status list for the error message
    # Join with a JS "\n" escape: a real newline would break the YAML block
    status_list = "\\n".join(f"- \\`{current}\\`" for current, _, _ in promotions)

    return f"""name: Approve Command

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
            const comment = context.payload.comment.body.trim();

            // Only process if comment is exactly /approve
            if (comment !== '/approve') {{
              return;
            }}

            const issue = context.payload.issue;
            const labels = issue.labels.map(l => l.name);

            // Define the promotion paths: [current_status, next_status]
            const promotions = {{
{promotions_block}
            }};

            let promoted = false;
            let oldStatus = null;
            let newStatus = null;

            // Check which status the issue currently has and promote it
            for (const [currentStatus, nextStatus] of Object.entries(promotions)) {{
              if (labels.includes(currentStatus)) {{
                // Remove old status
                await github.rest.issues.removeLabel({{
                  owner: context.repo.owner,
                  repo: context.repo.repo,
                  issue_number: issue.number,
                  name: currentStatus
                }}).catch(() => {{}}); // Ignore errors if label doesn't exist

                // Add new status
                await github.rest.issues.addLabels({{
                  owner: context.repo.owner,
                  repo: context.repo.repo,
                  issue_number: issue.number,
                  labels: [nextStatus]
                }});

                oldStatus = currentStatus;
                newStatus = nextStatus;
                promoted = true;
                break;
              }}
            }}

            // Post confirmation comment
            if (promoted) {{
              await github.rest.issues.createComment({{
                owner: context.repo.owner,
                repo: context.repo.repo,
                issue_number: issue.number,
                body: `✅ Status promoted: \\`${{oldStatus}}\\` → \\`${{newStatus}}\\`\\n\\nThe bot can now pick up this issue for the next step.`
              }});
            }} else {{
              // No matching status found
              await github.rest.issues.createComment({{
                owner: context.repo.owner,
                repo: context.repo.repo,
                issue_number: issue.number,
                body: `⚠️ Cannot promote issue. The issue must have one of these statuses:\\n{status_list}\\n\\nCurrent labels: ${{labels.filter(l => l.startsWith('status-')).join(', ') || 'none'}}`
              }});
            }}
"""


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
        workflows_dir / "approve-command.yml": generate_approve_command_yml(promotions),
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
