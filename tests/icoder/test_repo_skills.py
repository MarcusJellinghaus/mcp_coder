"""Tests for the repository's own ``.claude/skills`` frontmatter."""

from __future__ import annotations

from pathlib import Path

import pytest

from mcp_coder.icoder.skills import ClaudeSkill, load_skills

REPO_ROOT = Path(__file__).resolve().parents[2]

SET_STATUS_TOOL = "mcp__mcp-workspace__github_issue_set_status"
GIT_BRANCH_TOOL = "mcp__mcp-workspace__git_branch"
MERGE_PR_GRANT = "Bash(mcp-coder gh-tool merge-pr *)"
CONFIG_GET_GRANT = "Bash(mcp-coder config get *)"
WATCH_GRANT = "Bash(mcp-coder watch *)"

STATUS_SKILLS = [
    "issue_approve",
    "plan_approve",
    "implementation_needs_rework",
    "implementation_approve",
    "implement_direct",
    "pr_comment_triage",
]


@pytest.fixture(name="repo_skills", scope="module")
def fixture_repo_skills() -> dict[str, ClaudeSkill]:
    """Load the repository's skills, keyed by directory name."""
    return {skill.name: skill for skill in load_skills(REPO_ROOT)}


def test_all_repo_skills_load(repo_skills: dict[str, ClaudeSkill]) -> None:
    """Every ``.claude/skills/*/SKILL.md`` parses (none skipped by the loader)."""
    skill_files = sorted((REPO_ROOT / ".claude" / "skills").glob("*/SKILL.md"))
    assert skill_files
    assert sorted(repo_skills) == sorted(f.parent.name for f in skill_files)


def test_pr_comment_triage_is_user_only(repo_skills: dict[str, ClaudeSkill]) -> None:
    """``pr_comment_triage`` carries write grants, so it must be user-only."""
    assert repo_skills["pr_comment_triage"].disable_model_invocation is True


def test_epic_run_is_user_only(repo_skills: dict[str, ClaudeSkill]) -> None:
    """``epic_run`` writes statuses, commits and may merge, so it is user-only.

    It commits through ``commit-pusher``, merges through ``epic-run-operator``
    when merge is on for the run (config ``epic_run.merge`` or the journal).
    """
    assert repo_skills["epic_run"].disable_model_invocation is True


def test_epic_run_grants(repo_skills: dict[str, ClaudeSkill]) -> None:
    """``epic_run`` grants no write tool itself and pre-approves no rebase.

    Merging, branch switches / deletes and its status writes go through the
    ``epic-run-operator`` agent, whose hook grant outlives the user's reply.
    Of the ``mcp-coder`` commands, the skill pre-approves only the read-only
    ones: ``mcp-coder watch`` (the watcher and its ``--follow`` Monitor) and
    ``mcp-coder config get`` (run once per invocation: a skill grant lasts
    only for the current turn).
    """
    tools = [str(entry) for entry in repo_skills["epic_run"].allowed_tools]
    for grant in (GIT_BRANCH_TOOL, SET_STATUS_TOOL, MERGE_PR_GRANT):
        assert grant not in tools
    assert not [entry for entry in tools if "git rebase" in entry]
    assert sorted(entry for entry in tools if "mcp-coder" in entry) == sorted(
        [WATCH_GRANT, CONFIG_GET_GRANT]
    )


@pytest.mark.parametrize("forbidden", ["set-status", "remote get-url"])
def test_no_obsolete_bash_grants(
    repo_skills: dict[str, ClaudeSkill], forbidden: str
) -> None:
    """No skill pre-approves the replaced ``set-status`` or dead ``get-url`` Bash."""
    offenders = [
        f"{name}: {entry}"
        for name, skill in repo_skills.items()
        for entry in skill.allowed_tools
        if forbidden in str(entry)
    ]
    assert not offenders


@pytest.mark.parametrize("skill_name", STATUS_SKILLS)
def test_status_skills_grant_set_status_tool(
    repo_skills: dict[str, ClaudeSkill], skill_name: str
) -> None:
    """Each skill that changes a workflow status pre-approves the MCP status tool."""
    assert SET_STATUS_TOOL in repo_skills[skill_name].allowed_tools
