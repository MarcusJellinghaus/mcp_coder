"""Tests for _compute_exit_code: how each verify section affects the exit code."""

from typing import Any

from mcp_coder.cli.commands.verify_exit_code import _compute_exit_code

# ---------------------------------------------------------------------------
# Helpers to build mock domain results
# ---------------------------------------------------------------------------


def _make_claude_result(ok: bool = True) -> dict[str, Any]:
    """Build a mock verify_claude() result."""
    if ok:
        return {
            "cli_found": {"ok": True, "value": "YES"},
            "cli_path": {"ok": True, "value": "/usr/bin/claude"},
            "cli_version": {"ok": True, "value": "1.0.0"},
            "cli_works": {"ok": True, "value": "YES"},
            "api_integration": {"ok": True, "value": "OK", "error": None},
            "overall_ok": True,
        }
    return {
        "cli_found": {"ok": False, "value": "NO"},
        "cli_works": {"ok": False, "value": "NO"},
        "api_integration": {"ok": False, "value": "FAILED", "error": "not found"},
        "overall_ok": False,
    }


def _make_langchain_result(ok: bool = True) -> dict[str, Any]:
    """Build a mock verify_langchain() result."""
    if ok:
        return {
            "backend": {"ok": True, "value": "openai"},
            "model": {"ok": True, "value": "gpt-4"},
            "api_key": {"ok": True, "value": "sk-ab...7x2f", "source": "env var"},
            "langchain_core": {"ok": True, "value": "installed"},
            "backend_package": {"ok": True, "value": "langchain-openai installed"},
            "overall_ok": True,
        }
    return {
        "backend": {"ok": True, "value": "openai"},
        "model": {"ok": True, "value": "gpt-4"},
        "api_key": {"ok": False, "value": None, "source": None},
        "langchain_core": {"ok": True, "value": "installed"},
        "backend_package": {"ok": False, "value": "langchain-openai not installed"},
        "overall_ok": False,
    }


def _make_mlflow_result(
    installed: bool = True,
    enabled: bool = False,
    healthy: bool = True,
) -> dict[str, Any]:
    """Build a mock verify_mlflow() result."""
    if not installed:
        return {
            "installed": {"ok": False, "value": "not installed"},
            "overall_ok": True,
        }
    result: dict[str, Any] = {
        "installed": {"ok": True, "value": "version 2.10.0"},
    }
    if not enabled:
        result["enabled"] = {"ok": False, "value": "disabled"}
        result["overall_ok"] = True
        return result
    result["enabled"] = {"ok": True, "value": "(config.toml)"}
    if healthy:
        result["tracking_uri"] = {"ok": True, "value": "http://localhost:5000"}
        result["connection"] = {"ok": True, "value": "tracking server reachable"}
        result["experiment"] = {"ok": True, "value": '"default" (exists)'}
        result["artifact_location"] = {
            "ok": True,
            "value": "not configured (using default)",
        }
        result["overall_ok"] = True
    else:
        result["tracking_uri"] = {
            "ok": False,
            "value": "http://bad:5000",
            "error": "invalid",
        }
        result["connection"] = {
            "ok": False,
            "value": "unreachable: connection refused",
        }
        result["experiment"] = {
            "ok": False,
            "value": '"default" (could not check)',
        }
        result["artifact_location"] = {
            "ok": True,
            "value": "not configured (using default)",
        }
        result["overall_ok"] = False
    return result


class TestToolsExposedExitCode:
    """Exit-code effect of the tools_exposed_ok signal (claude only)."""

    def test_claude_active_tools_exposed_fail_exit_1(self) -> None:
        """Exit 1 when tools_exposed_ok=False and claude is active."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                tools_exposed_ok=False,
            )
            == 1
        )

    def test_claude_active_tools_exposed_none_no_effect(self) -> None:
        """Exit 0 when tools_exposed_ok=None (neutral) and claude is active."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                tools_exposed_ok=None,
            )
            == 0
        )

    def test_langchain_active_tools_exposed_fail_no_effect(self) -> None:
        """Exit 0 when tools_exposed_ok=False but langchain is active."""
        assert (
            _compute_exit_code(
                "langchain",
                _make_claude_result(),
                _make_langchain_result(),
                _make_mlflow_result(installed=False),
                tools_exposed_ok=False,
            )
            == 0
        )


class TestMcpConfigExitCode:
    """Exit-code effect of the mcp_config_ok signal (provider-independent)."""

    def test_claude_active_mcp_config_fail_exit_1(self) -> None:
        """Exit 1 when mcp_config_ok=False and claude is active."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                mcp_config_ok=False,
            )
            == 1
        )

    def test_langchain_active_mcp_config_fail_exit_1(self) -> None:
        """Exit 1 when mcp_config_ok=False and langchain is active.

        Malformed .mcp.json breaks all providers, so the failure is
        provider-independent.
        """
        assert (
            _compute_exit_code(
                "langchain",
                _make_claude_result(),
                _make_langchain_result(),
                _make_mlflow_result(installed=False),
                mcp_config_ok=False,
            )
            == 1
        )

    def test_mcp_config_none_no_effect(self) -> None:
        """Exit 0 when mcp_config_ok=None (neutral / not checked)."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                mcp_config_ok=None,
            )
            == 0
        )

    def test_mcp_config_true_no_effect(self) -> None:
        """Exit 0 when mcp_config_ok=True (well-formed / empty)."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                mcp_config_ok=True,
            )
            == 0
        )


class TestJenkinsExitCode:
    """Exit-code effect of the jenkins_ok signal (gated on [jenkins] being set)."""

    def test_jenkins_fail_exit_1(self) -> None:
        """Exit 1 when jenkins_ok=False (configured and broken)."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                jenkins_ok=False,
            )
            == 1
        )

    def test_jenkins_none_no_effect(self) -> None:
        """Exit 0 when jenkins_ok=None ([jenkins] unconfigured -> neutral)."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                jenkins_ok=None,
            )
            == 0
        )

    def test_jenkins_true_no_effect(self) -> None:
        """Exit 0 when jenkins_ok=True."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                jenkins_ok=True,
            )
            == 0
        )


class TestPromptsExitCode:
    """Exit-code effect of the prompts_ok signal (provider-independent).

    A configured prompt path that does not resolve is a misconfiguration
    whatever the active provider is, so this is a new exit-1 path for claude
    users too. The default stays ``True`` so every pre-existing call site and
    test keeps its exit code.
    """

    def test_claude_active_prompts_not_ok_exit_1(self) -> None:
        """Exit 1 when prompts_ok=False and claude is active."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                prompts_ok=False,
            )
            == 1
        )

    def test_langchain_active_prompts_not_ok_exit_1(self) -> None:
        """Exit 1 when prompts_ok=False and langchain is active."""
        assert (
            _compute_exit_code(
                "langchain",
                _make_claude_result(),
                _make_langchain_result(),
                _make_mlflow_result(installed=False),
                prompts_ok=False,
            )
            == 1
        )

    def test_prompts_ok_true_no_effect(self) -> None:
        """Exit 0 when prompts_ok=True (every prompt resolved)."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                prompts_ok=True,
            )
            == 0
        )

    def test_prompts_ok_defaults_to_true(self) -> None:
        """Omitting the parameter is neutral, so existing callers are unchanged."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
            )
            == 0
        )


class TestProjectExitCode:
    """Exit-code effect of the project_ok signal (provider-independent)."""

    def test_project_not_ok_exit_1(self) -> None:
        """Exit 1 when the PROJECT section printed an [ERR] row."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                project_ok=False,
            )
            == 1
        )

    def test_project_ok_true_no_effect(self) -> None:
        """Exit 0 when project_ok=True."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                project_ok=True,
            )
            == 0
        )


class TestFileAccessExitCode:
    """Exit-code effect of the file_access_ok signal (provider-independent)."""

    def test_file_access_not_ok_exit_1(self) -> None:
        """Exit 1 when the FILE ACCESS section printed an [ERR] row."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
                file_access_ok=False,
            )
            == 1
        )

    def test_file_access_default_no_effect(self) -> None:
        """Exit 0 when file_access_ok is left at its default."""
        assert (
            _compute_exit_code(
                "claude",
                _make_claude_result(),
                None,
                _make_mlflow_result(installed=False),
            )
            == 0
        )
