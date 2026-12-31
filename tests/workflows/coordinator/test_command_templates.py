"""Tests for coordinator command template constants.

This module contains pure template-string assertions over the
CREATE_PLAN_COMMAND_*, IMPLEMENT_COMMAND_*, CREATE_PR_COMMAND_*, and
DEFAULT_TEST_COMMAND* constants from the coordinator package.
"""

import re

import pytest

from mcp_coder.config.workflow_mapping import WORKFLOW_MAPPING
from mcp_coder.jenkins_operations.executor import (
    SECTION_END_MARKER,
    SECTION_START_MARKER,
)
from mcp_coder.llm.claude_settings import MCP_TIMEOUT_MS
from mcp_coder.workflows.coordinator import (
    ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
    ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
    ANALYSE_ISSUE_COMMAND_TEMPLATE,
    ANALYSE_ISSUE_COMMAND_WINDOWS,
    CREATE_PLAN_COMMAND_TEMPLATE,
    CREATE_PLAN_COMMAND_WINDOWS,
    CREATE_PR_COMMAND_TEMPLATE,
    CREATE_PR_COMMAND_WINDOWS,
    DEFAULT_TEST_COMMAND,
    DEFAULT_TEST_COMMAND_WINDOWS,
    FIX_CI_COMMAND_TEMPLATE,
    FIX_CI_COMMAND_WINDOWS,
    FIX_CONFLICT_COMMAND_TEMPLATE,
    FIX_CONFLICT_COMMAND_WINDOWS,
    IMPLEMENT_COMMAND_TEMPLATE,
    IMPLEMENT_COMMAND_WINDOWS,
    REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
    REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
    REVIEW_PLAN_COMMAND_TEMPLATE,
    REVIEW_PLAN_COMMAND_WINDOWS,
    TEST_COMMAND_TEMPLATES,
    WORKFLOW_TEMPLATES,
)


def test_windows_template_echoes_section_markers() -> None:
    """The Windows template echoes both Executor section markers literally."""
    assert f"echo {SECTION_START_MARKER}  =====" in IMPLEMENT_COMMAND_WINDOWS
    assert f"echo {SECTION_END_MARKER} =====" in IMPLEMENT_COMMAND_WINDOWS


class TestCommandTemplates:
    """Tests for command template strings."""

    def test_templates_do_not_contain_update_labels_flag(self) -> None:
        """Assert --update-labels is absent from all 6 command templates."""
        templates = [
            ("CREATE_PLAN_COMMAND_TEMPLATE", CREATE_PLAN_COMMAND_TEMPLATE),
            ("IMPLEMENT_COMMAND_TEMPLATE", IMPLEMENT_COMMAND_TEMPLATE),
            ("CREATE_PR_COMMAND_TEMPLATE", CREATE_PR_COMMAND_TEMPLATE),
            ("CREATE_PLAN_COMMAND_WINDOWS", CREATE_PLAN_COMMAND_WINDOWS),
            ("IMPLEMENT_COMMAND_WINDOWS", IMPLEMENT_COMMAND_WINDOWS),
            ("CREATE_PR_COMMAND_WINDOWS", CREATE_PR_COMMAND_WINDOWS),
            ("ANALYSE_ISSUE_COMMAND_TEMPLATE", ANALYSE_ISSUE_COMMAND_TEMPLATE),
            ("ANALYSE_ISSUE_COMMAND_WINDOWS", ANALYSE_ISSUE_COMMAND_WINDOWS),
            (
                "ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE",
                ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
            ),
            ("ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS", ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS),
        ]
        for name, template in templates:
            assert "--update-labels" not in template, (
                f"{name} still contains --update-labels"
            )


class TestTemplateWatchdogLines:
    """Tests for watchdog set-status lines in coordinator templates."""

    # -- Exit code capture --

    def test_linux_templates_capture_exit_code(self) -> None:
        """All 3 Linux templates contain RC=$?."""
        for template in (
            CREATE_PLAN_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
        ):
            assert "RC=$?" in template, f"Missing RC=$? in {template[:40]}"

    def test_windows_templates_capture_exit_code(self) -> None:
        """All 3 Windows templates contain set RC=%ERRORLEVEL%."""
        for template in (
            CREATE_PLAN_COMMAND_WINDOWS,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert "set RC=%ERRORLEVEL%" in template, (
                f"Missing set RC=%ERRORLEVEL% in {template[:40]}"
            )

    def test_linux_templates_echo_rc(self) -> None:
        """All 3 Linux templates echo RC after capturing it."""
        for template in (
            CREATE_PLAN_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
        ):
            assert "echo RC=$RC" in template, f"Missing echo RC=$RC in {template[:40]}"

    def test_windows_templates_echo_rc(self) -> None:
        """All 3 Windows templates echo RC after capturing it."""
        for template in (
            CREATE_PLAN_COMMAND_WINDOWS,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert "echo RC=%RC%" in template, (
                f"Missing echo RC=%RC% in {template[:40]}"
            )

    # -- Watchdog lines --

    def test_linux_templates_have_watchdog_line(self) -> None:
        """Each Linux template has the correct set-status --from-status --force || true."""
        cases = [
            (
                CREATE_PLAN_COMMAND_TEMPLATE,
                "set-status status-03f:planning-failed "
                "--from-status status-03:planning",
            ),
            (
                IMPLEMENT_COMMAND_TEMPLATE,
                "set-status status-06f:implementing-failed "
                "--from-status status-06:implementing",
            ),
            (
                CREATE_PR_COMMAND_TEMPLATE,
                "set-status status-09f:pr-creating-failed "
                "--from-status status-09:pr-creating",
            ),
            (
                REVIEW_PLAN_COMMAND_TEMPLATE,
                "set-status status-14f:plan-review-failed "
                "--from-status status-14i:plan-reviewing",
            ),
            (
                REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
                "set-status status-17f:code-review-failed "
                "--from-status status-17i:code-reviewing",
            ),
            (
                ANALYSE_ISSUE_COMMAND_TEMPLATE,
                "set-status status-11f:issue-analysis-failed "
                "--from-status status-11i:issue-analysing",
            ),
            (
                ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
                "set-status status-11f:issue-analysis-failed "
                "--from-status status-11ai:issue-analysing-auto",
            ),
        ]
        for template, expected_fragment in cases:
            assert expected_fragment in template
            assert "--force || true" in template

    def test_windows_templates_have_watchdog_line(self) -> None:
        """Each Windows template has the correct set-status --from-status --force."""
        cases = [
            (
                CREATE_PLAN_COMMAND_WINDOWS,
                "set-status status-03f:planning-failed "
                "--from-status status-03:planning",
            ),
            (
                IMPLEMENT_COMMAND_WINDOWS,
                "set-status status-06f:implementing-failed "
                "--from-status status-06:implementing",
            ),
            (
                CREATE_PR_COMMAND_WINDOWS,
                "set-status status-09f:pr-creating-failed "
                "--from-status status-09:pr-creating",
            ),
            (
                REVIEW_PLAN_COMMAND_WINDOWS,
                "set-status status-14f:plan-review-failed "
                "--from-status status-14i:plan-reviewing",
            ),
            (
                REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
                "set-status status-17f:code-review-failed "
                "--from-status status-17i:code-reviewing",
            ),
            (
                ANALYSE_ISSUE_COMMAND_WINDOWS,
                "set-status status-11f:issue-analysis-failed "
                "--from-status status-11i:issue-analysing",
            ),
            (
                ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
                "set-status status-11f:issue-analysis-failed "
                "--from-status status-11ai:issue-analysing-auto",
            ),
        ]
        for template, expected_fragment in cases:
            assert expected_fragment in template
            assert "--force" in template

    # -- Exit with captured RC --

    def test_linux_templates_exit_with_captured_rc(self) -> None:
        """All 3 Linux templates end with exit $RC."""
        for template in (
            CREATE_PLAN_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
        ):
            assert "exit $RC" in template

    def test_windows_templates_exit_with_captured_rc(self) -> None:
        """All 3 Windows templates end with exit /b %RC%."""
        for template in (
            CREATE_PLAN_COMMAND_WINDOWS,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert "exit /b %RC%" in template

    # -- Issue number flag --

    def test_create_plan_templates_pass_issue_number(self) -> None:
        """Create-plan and analyse-issue templates pass --issue to the watchdog."""
        for template in (
            CREATE_PLAN_COMMAND_TEMPLATE,
            CREATE_PLAN_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert "--issue {issue_number}" in template

    def test_analyse_issue_auto_templates_pass_auto_approve(self) -> None:
        """The analyse-issue-auto command line carries --auto-approve."""
        for template in (
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert (
                "mcp-coder --log-level {log_level} analyse-issue {issue_number}"
                " --auto-approve --project-dir"
            ) in template
        for template in (ANALYSE_ISSUE_COMMAND_TEMPLATE, ANALYSE_ISSUE_COMMAND_WINDOWS):
            assert "--auto-approve" not in template

    def test_implement_and_pr_templates_no_issue_flag(self) -> None:
        """Implement/create-pr watchdog lines do NOT contain --issue."""
        for template in (
            IMPLEMENT_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
        ):
            # Find the watchdog line and check it doesn't have --issue
            for line in template.splitlines():
                if "set-status" in line and "--from-status" in line:
                    assert "--issue" not in line, (
                        f"Unexpected --issue in watchdog line: {line}"
                    )

    # -- Project dir in watchdog lines --

    def test_watchdog_lines_include_project_dir(self) -> None:
        """All watchdog set-status lines must include --project-dir."""
        linux_templates = (
            CREATE_PLAN_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
        )
        windows_templates = (
            CREATE_PLAN_COMMAND_WINDOWS,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        )
        for template in linux_templates:
            found = False
            for line in template.splitlines():
                if "set-status" in line and "--from-status" in line:
                    found = True
                    assert "--project-dir /workspace/repo" in line, (
                        f"Missing --project-dir /workspace/repo in: {line}"
                    )
            assert found, "No watchdog line found in Linux template"

        for template in windows_templates:
            found = False
            for line in template.splitlines():
                if "set-status" in line and "--from-status" in line:
                    found = True
                    assert "--project-dir %WORKSPACE%\\repo" in line, (
                        f"Missing --project-dir %WORKSPACE%\\repo in: {line}"
                    )
            assert found, "No watchdog line found in Windows template"

    # -- Placeholder resolution --

    @pytest.mark.parametrize(
        "template,kwargs",
        [
            pytest.param(
                CREATE_PLAN_COMMAND_TEMPLATE,
                {"log_level": "debug", "issue_number": "42"},
                id="create-plan-linux",
            ),
            pytest.param(
                CREATE_PLAN_COMMAND_WINDOWS,
                {"log_level": "debug", "issue_number": "42"},
                id="create-plan-windows",
            ),
            pytest.param(
                IMPLEMENT_COMMAND_TEMPLATE,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="implement-linux",
            ),
            pytest.param(
                IMPLEMENT_COMMAND_WINDOWS,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="implement-windows",
            ),
            pytest.param(
                CREATE_PR_COMMAND_TEMPLATE,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="create-pr-linux",
            ),
            pytest.param(
                CREATE_PR_COMMAND_WINDOWS,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="create-pr-windows",
            ),
            pytest.param(
                REVIEW_PLAN_COMMAND_TEMPLATE,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="review-plan-linux",
            ),
            pytest.param(
                REVIEW_PLAN_COMMAND_WINDOWS,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="review-plan-windows",
            ),
            pytest.param(
                REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="review-implementation-linux",
            ),
            pytest.param(
                REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
                {"log_level": "debug", "branch_name": "feat-x"},
                id="review-implementation-windows",
            ),
            pytest.param(
                ANALYSE_ISSUE_COMMAND_TEMPLATE,
                {"log_level": "debug", "issue_number": "42"},
                id="analyse-issue-linux",
            ),
            pytest.param(
                ANALYSE_ISSUE_COMMAND_WINDOWS,
                {"log_level": "debug", "issue_number": "42"},
                id="analyse-issue-windows",
            ),
            pytest.param(
                ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
                {"log_level": "debug", "issue_number": "42"},
                id="analyse-issue-auto-linux",
            ),
            pytest.param(
                ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
                {"log_level": "debug", "issue_number": "42"},
                id="analyse-issue-auto-windows",
            ),
        ],
    )
    def test_templates_placeholders_still_resolve(
        self, template: str, kwargs: dict[str, str]
    ) -> None:
        """Each template formats without KeyError using only its declared kwargs."""
        result = template.format(**kwargs)
        # After formatting, no unresolved Python format placeholders should remain.
        assert not re.search(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", result), (
            f"Unresolved placeholder in formatted template: {result!r}"
        )

    # -- Recovery matrix comment --

    def test_recovery_matrix_comment_present(self) -> None:
        """The inline comment block is present in command_templates.py source."""
        import inspect

        from mcp_coder.workflows.coordinator import command_templates

        source = inspect.getsource(command_templates)
        assert "Recovery matrix" in source
        assert "Silent death" in source
        assert "Hard kill" in source


class TestTypeStubSyncStepRemoved:
    """Verify the type-stub uv sync step is absent from every template."""

    def test_linux_templates_have_no_type_stub_sync(self) -> None:
        """No Linux template re-syncs the lockfile for type stubs."""
        for template in (
            DEFAULT_TEST_COMMAND,
            CREATE_PLAN_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            FIX_CI_COMMAND_TEMPLATE,
            FIX_CONFLICT_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
        ):
            assert "uv sync --inexact --extra types" not in template

    def test_windows_templates_have_no_type_stub_sync(self) -> None:
        """No Windows template re-syncs the lockfile for type stubs."""
        for template in (
            DEFAULT_TEST_COMMAND_WINDOWS,
            CREATE_PLAN_COMMAND_WINDOWS,
            IMPLEMENT_COMMAND_WINDOWS,
            CREATE_PR_COMMAND_WINDOWS,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
            FIX_CI_COMMAND_WINDOWS,
            FIX_CONFLICT_COMMAND_WINDOWS,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        ):
            assert "uv sync --inexact --project" not in template
            assert "Install type stubs in project environment" not in template


class TestTestCommandToolkitNeutral:
    """The coordinator test templates do not probe mcp-tools-py."""

    @pytest.mark.parametrize(
        "template",
        [DEFAULT_TEST_COMMAND, DEFAULT_TEST_COMMAND_WINDOWS],
        ids=["linux", "windows"],
    )
    def test_no_mcp_tools_py_probe(self, template: str) -> None:
        """Neither rendered test template mentions mcp-tools-py."""
        assert "mcp-tools-py" not in template.format(log_level="INFO")

    def test_windows_verify_targets_repo(self) -> None:
        """The Windows test template runs verify against the cloned repo."""
        rendered = DEFAULT_TEST_COMMAND_WINDOWS.format(log_level="INFO")
        assert (
            r"mcp-coder verify --project-dir %WORKSPACE%\repo" in rendered.splitlines()
        )


class TestWorkflowTemplates:
    """Tests for the data-driven WORKFLOW_TEMPLATES dispatch table."""

    def test_every_mapping_workflow_has_template(self) -> None:
        """Every workflow in WORKFLOW_MAPPING has a WORKFLOW_TEMPLATES entry.

        This is the structural invariant that replaces the silent-fallthrough
        failure mode: a workflow present in WORKFLOW_MAPPING but missing its
        template would raise KeyError at dispatch instead of misrouting.
        """
        mapping_workflows = {config["workflow"] for config in WORKFLOW_MAPPING.values()}
        assert mapping_workflows <= set(WORKFLOW_TEMPLATES)

    def test_templates_map_to_expected_constants(self) -> None:
        """Each WORKFLOW_TEMPLATES entry pairs the correct (linux, windows) constants."""
        assert WORKFLOW_TEMPLATES["create-plan"] == (
            CREATE_PLAN_COMMAND_TEMPLATE,
            CREATE_PLAN_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["implement"] == (
            IMPLEMENT_COMMAND_TEMPLATE,
            IMPLEMENT_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["create-pr"] == (
            CREATE_PR_COMMAND_TEMPLATE,
            CREATE_PR_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["review-plan"] == (
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["review-implementation"] == (
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["fix-conflict"] == (
            FIX_CONFLICT_COMMAND_TEMPLATE,
            FIX_CONFLICT_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["fix-ci"] == (
            FIX_CI_COMMAND_TEMPLATE,
            FIX_CI_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["analyse-issue"] == (
            ANALYSE_ISSUE_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_COMMAND_WINDOWS,
        )
        assert WORKFLOW_TEMPLATES["analyse-issue-auto"] == (
            ANALYSE_ISSUE_AUTO_COMMAND_TEMPLATE,
            ANALYSE_ISSUE_AUTO_COMMAND_WINDOWS,
        )

    def test_all_templates_format_uniformly_with_all_kwargs(self) -> None:
        """Every WORKFLOW_TEMPLATES pair formats with all three kwargs, no KeyError.

        Locks in the invariant that the dispatch site can call
        ``tpl.format(log_level=..., issue_number=..., branch_name=...)`` uniformly
        for every workflow: review/implement/create-pr use only ``{branch_name}``,
        create-plan only ``{issue_number}``, and ``str.format`` silently ignores
        the extra kwargs.
        """
        for workflow, (linux_tpl, windows_tpl) in WORKFLOW_TEMPLATES.items():
            for tpl in (linux_tpl, windows_tpl):
                # Must not raise KeyError for any entry.
                result = tpl.format(log_level="info", issue_number=1, branch_name="x")
                assert not re.search(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", result), (
                    f"Unresolved placeholder for workflow {workflow!r}"
                )


class TestReviewTemplateVerbs:
    """Tests that the review templates carry their expected verbs and checkout."""

    def test_review_plan_templates_have_verb(self) -> None:
        """Both review-plan templates invoke the review-plan verb."""
        for template in (REVIEW_PLAN_COMMAND_TEMPLATE, REVIEW_PLAN_COMMAND_WINDOWS):
            assert "review-plan" in template

    def test_review_implementation_templates_have_verb(self) -> None:
        """Both review-implementation templates invoke the verb."""
        for template in (
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
        ):
            assert "review-implementation" in template

    def test_review_linux_templates_checkout_branch(self) -> None:
        """Linux review templates check out the feature branch via {branch_name}."""
        for template in (
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
        ):
            assert "git checkout {branch_name}" in template

    def test_review_templates_have_no_update_issue_labels_flag(self) -> None:
        """Review templates are config-driven: no --update-issue-labels flag."""
        for template in (
            REVIEW_PLAN_COMMAND_TEMPLATE,
            REVIEW_PLAN_COMMAND_WINDOWS,
            REVIEW_IMPLEMENTATION_COMMAND_TEMPLATE,
            REVIEW_IMPLEMENTATION_COMMAND_WINDOWS,
        ):
            assert "--update-issue-labels" not in template


class TestMcpConfigPerPlatform:
    """Linux templates must not name the Windows MCP config file."""

    def test_linux_templates_leave_mcp_config_to_auto_detection(self) -> None:
        """Without --mcp-config, mcp-coder prefers .mcp.linux.json."""
        for workflow, (linux, windows) in WORKFLOW_TEMPLATES.items():
            assert "--mcp-config" not in linux, workflow
            assert "--mcp-config .mcp.json" in windows, workflow

    def test_linux_test_command_uses_linux_config(self) -> None:
        """The smoke test calls claude directly, which has no auto-detection."""
        assert ".mcp.json" not in DEFAULT_TEST_COMMAND
        assert "claude --mcp-config .mcp.linux.json" in DEFAULT_TEST_COMMAND
        assert "MCP_CODER_VENV_DIR" not in DEFAULT_TEST_COMMAND


class TestFixConflictTemplateLlmArgs:
    """The fix-conflict templates set up the LLM rebase fallback."""

    def test_only_test_commands_export_mcp_timeout(self) -> None:
        """Only the test-command templates export MCP_TIMEOUT.

        No workflow template sets MCP_TIMEOUT, so prepare_llm_environment
        supplies it for their LLM runs.
        """
        export = f"MCP_TIMEOUT={MCP_TIMEOUT_MS}"
        for template in (FIX_CONFLICT_COMMAND_TEMPLATE, FIX_CONFLICT_COMMAND_WINDOWS):
            assert "fix-conflict" in template
        for linux, windows in WORKFLOW_TEMPLATES.values():
            assert "MCP_TIMEOUT" not in linux
            assert "MCP_TIMEOUT" not in windows
        for template in TEST_COMMAND_TEMPLATES.values():
            assert export in template

    def test_linux_template_logs_claude_version(self) -> None:
        """The Linux template logs the Claude CLI version."""
        assert "which claude && claude --version" in FIX_CONFLICT_COMMAND_TEMPLATE


class TestImplementTemplateProjectVenv:
    """The Linux implement template points the checks at the project venv."""

    VENV_LINE = (
        "if [ -x .venv/bin/python ]; then export VIRTUAL_ENV=/workspace/repo/.venv; fi"
    )

    def test_linux_template_exports_virtual_env(self) -> None:
        """The guarded VIRTUAL_ENV export is a line of the Linux template."""
        assert self.VENV_LINE in IMPLEMENT_COMMAND_TEMPLATE.splitlines()

    def test_virtual_env_line_precedes_implement_command(self) -> None:
        """VIRTUAL_ENV is exported before mcp-coder implement runs."""
        lines = IMPLEMENT_COMMAND_TEMPLATE.splitlines()
        implement_index = next(
            i
            for i, line in enumerate(lines)
            if "mcp-coder --log-level {log_level} implement" in line
        )
        assert lines.index(self.VENV_LINE) < implement_index

    def test_virtual_env_line_has_no_shell_expansion(self) -> None:
        """The line has no $ or backtick, which the outer bash -c would expand."""
        line = next(
            line
            for line in IMPLEMENT_COMMAND_TEMPLATE.splitlines()
            if "VIRTUAL_ENV" in line
        )
        assert "$" not in line
        assert "`" not in line

    def test_linux_template_still_formats(self) -> None:
        """The template formats with its declared placeholders."""
        result = IMPLEMENT_COMMAND_TEMPLATE.format(branch_name="b", log_level="INFO")
        assert self.VENV_LINE in result.splitlines()
