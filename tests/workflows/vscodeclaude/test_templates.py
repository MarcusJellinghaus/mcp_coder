"""Tests for vscodeclaude template strings."""

import json

from mcp_coder.workflows.vscodeclaude.templates import (
    BANNER_TEMPLATE,
    GITIGNORE_ENTRY,
    INTERVENTION_LINE,
    INTERVENTION_WARNING,
    LAUNCHER_POSIX,
    LAUNCHER_WINDOWS,
    STATUS_FILE_TEMPLATE,
    STATUS_NOTE_TEMPLATE,
    TASKS_JSON_TEMPLATE,
)


def test_tasks_json_template_formats_to_valid_json() -> None:
    """The formatted tasks.json runs the startup script when the folder opens."""
    parsed = json.loads(TASKS_JSON_TEMPLATE.format(script_path="test.bat"))

    assert len(parsed["tasks"]) == 1
    task = parsed["tasks"][0]
    assert task["label"] == "VSCodeClaude Startup"
    assert task["command"] == "test.bat"
    assert task["runOptions"]["runOn"] == "folderOpen"
    assert task["presentation"]["reveal"] == "always"


def test_status_file_template_has_placeholders() -> None:
    """STATUS_FILE_TEMPLATE carries every placeholder its writer fills."""
    for name in (
        "issue_number",
        "title",
        "status_emoji",
        "status_name",
        "repo",
        "branch",
        "started_at",
        "intervention_line",
        "issue_url",
    ):
        assert "{" + name + "}" in STATUS_FILE_TEMPLATE


def test_status_file_template_format_substitution() -> None:
    """The formatted status file names the issue, its title and its URL."""
    rendered = STATUS_FILE_TEMPLATE.format(
        issue_number=123,
        title="Test Issue",
        status_emoji="U+1F504",
        status_name="in-progress",
        repo="owner/repo",
        branch="main",
        started_at="2024-01-01T00:00:00Z",
        intervention_line="",
        issue_url="https://github.com/owner/repo/issues/123",
    )

    assert "Issue #123" in rendered
    assert "Test Issue" in rendered
    assert "https://github.com/owner/repo/issues/123" in rendered


def test_intervention_line_content() -> None:
    """INTERVENTION_LINE flags the session as an intervention."""
    assert "INTERVENTION" in INTERVENTION_LINE


def test_banner_template_has_placeholders() -> None:
    """BANNER_TEMPLATE carries every placeholder the banner fills."""
    for name in ("emoji", "issue_number", "title", "repo", "status", "issue_url"):
        assert "{" + name + "}" in BANNER_TEMPLATE


def test_banner_template_format_substitution() -> None:
    """The formatted banner shows the issue data between separator lines."""
    rendered = BANNER_TEMPLATE.format(
        emoji="\U0001f504",
        issue_number=123,
        title="Fix authentication bug in login handler",
        repo="owner/repo",
        status="status-07:code-review",
        issue_url="https://github.com/owner/repo/issues/123",
    )

    assert "Issue #123" in rendered
    assert "Fix authentication bug in login handler" in rendered
    assert "owner/repo" in rendered
    assert "status-07:code-review" in rendered
    assert "https://github.com/owner/repo/issues/123" in rendered
    assert "=" in rendered


def test_gitignore_entry_has_session_files() -> None:
    """GITIGNORE_ENTRY ignores the generated session files."""
    for name in (
        ".vscodeclaude_status.txt",
        ".vscodeclaude_analysis.json",
        ".vscodeclaude_start.bat",
        ".vscodeclaude_start.sh",
        "# VSCodeClaude session files",
    ):
        assert name in GITIGNORE_ENTRY


def test_launcher_windows_format_substitution() -> None:
    """LAUNCHER_WINDOWS is a thin launcher into ``session_setup``.

    The only placeholder is ``{mcp_coder_install_path}`` (to locate the
    coordinator venv's Python). ``%CD%`` is the session directory passed as the
    module argument and ``|| pause`` keeps the window open on interpreter
    startup failure. After substitution no ``{`` placeholder must remain.
    """
    rendered = LAUNCHER_WINDOWS.format(mcp_coder_install_path="C:\\tool")
    assert "python.exe" in rendered
    assert "-m mcp_coder.workflows.vscodeclaude.session_setup" in rendered
    assert '"%CD%"' in rendered
    assert "|| pause" in rendered
    assert "{" not in rendered


def test_launcher_posix_format_substitution() -> None:
    """LAUNCHER_POSIX is the POSIX counterpart of LAUNCHER_WINDOWS.

    It starts with a bash shebang, invokes the coordinator venv's Python via a
    forward-slash path, passes ``$PWD`` as the session directory, and uses
    ``read -r -p`` (the POSIX equivalent of ``pause``) on failure.
    """
    rendered = LAUNCHER_POSIX.format(mcp_coder_install_path="/opt/tool")
    assert rendered.startswith("#!/usr/bin/env bash")
    assert "/.venv/bin/python" in rendered
    assert "-m mcp_coder.workflows.vscodeclaude.session_setup" in rendered
    assert '"$PWD"' in rendered
    assert "read -r -p" in rendered
    assert "{" not in rendered


def test_gitignore_entry_ignores_session_json() -> None:
    """GITIGNORE_ENTRY ignores the generated session-spec JSON.

    ``session_setup`` consumes ``.vscodeclaude_session.json`` written at launch
    time; it is auto-generated and must not be committed (issue #695).
    """
    assert ".vscodeclaude_session.json" in GITIGNORE_ENTRY


def test_intervention_warning_text() -> None:
    """INTERVENTION_WARNING holds the verbatim ``!! INTERVENTION MODE`` block.

    ``render_banner`` is its consumer: the warning is printed by Python (no
    shell), so it carries no ``{}`` placeholder and reproduces the two key
    lines from the retired INTERVENTION_SCRIPT_* templates.
    """
    assert (
        "INTERVENTION MODE - Automation may be running elsewhere"
        in INTERVENTION_WARNING
    )
    assert "No automated analysis will run." in INTERVENTION_WARNING
    assert "{" not in INTERVENTION_WARNING


def test_status_note_template_format_substitution() -> None:
    """STATUS_NOTE_TEMPLATE wraps a comment body under a literal header."""
    rendered = STATUS_NOTE_TEMPLATE.format(
        comment_body="## ❌ Implementation Failed\nSome detail text."
    )
    assert "❌ Last automated note:" in rendered
    assert "## ❌ Implementation Failed\nSome detail text." in rendered
