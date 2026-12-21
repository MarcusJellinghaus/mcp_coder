"""Tests for the rebase prompts in ``prompts.md``.

Covers the ``Rebase Conflict Resolution`` and ``Rebase Regression Fix`` sections
used by the Python-driven rebase, including a drift check that keeps the
conflict prompt's strategy rows in sync with the repo-root ``SKILL.md``, plus a
guard that the legacy ``Automated Rebase`` section stays removed.
"""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.constants import PROMPTS_FILE_PATH
from mcp_coder.prompt_manager import get_prompt
from mcp_coder.toolkits.command import CommandToolkit
from mcp_coder.utils.toolkit_runner import DEFAULT_BINDINGS, llm_permissions
from mcp_coder.workflow_steps.rebase.prompt import (
    _build_regression_fix_prompt,
    _check_tool_texts,
    _marker_filter_text,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
_CONFLICT_HEADER = "Rebase Conflict Resolution"
_REGRESSION_HEADER = "Rebase Regression Fix"
# Static template text: applies to every toolkit and every grant state.
_TEST_SCOPE = (
    "When you re-run tests and the checks let you select them, run only the "
    "failing tests and the tests of the code you changed, not the full test "
    "suite, even if the project's rules ask for it."
)


def _normalize(line: str) -> str:
    """Collapse whitespace so table rows compare structurally."""
    return " ".join(line.split())


def _table_rows(lines: list[str]) -> set[str]:
    """Return normalized markdown table rows, excluding separator rows."""
    return {
        _normalize(line)
        for line in lines
        if line.strip().startswith("|") and "---" not in line
    }


def _skill_strategy_rows() -> set[str]:
    """Conflict-strategy table rows from the repo-root ``SKILL.md``."""
    skill_path = REPO_ROOT / ".claude" / "skills" / "rebase" / "SKILL.md"
    skill = skill_path.read_text(encoding="utf-8")
    section: list[str] = []
    capturing = False
    for line in skill.splitlines():
        stripped = line.strip()
        if stripped.startswith("## Conflict Resolution Strategies"):
            capturing = True
            continue
        if capturing and stripped.startswith("## "):
            break
        if capturing:
            section.append(line)
    return _table_rows(section)


def _skill_llm_strategy_rows() -> set[str]:
    """SKILL.md strategy rows the LLM handles.

    The ``pr_info/`` and lockfile rows are intentionally excluded: Python
    auto-resolves ``pr_info/`` conflicts and this repo has no tracked lockfile.
    """
    return {
        row
        for row in _skill_strategy_rows()
        if row.startswith(("| Code files", "| Test files", "| Config files"))
    }


def test_automated_rebase_section_removed() -> None:
    """The legacy marker-contract prompt section is gone (Step 6)."""
    with pytest.raises(ValueError, match="Automated Rebase"):
        get_prompt(str(PROMPTS_FILE_PATH), "Automated Rebase")


def test_prompt_conflict_strategy_matches_skill() -> None:
    """The LLM-handled SKILL.md strategy rows appear in the conflict prompt."""
    prompt = get_prompt(str(PROMPTS_FILE_PATH), _CONFLICT_HEADER)
    prompt_rows = _table_rows(prompt.splitlines())
    skill_rows = _skill_llm_strategy_rows()
    assert len(skill_rows) == 3  # guard: the SKILL rows were actually located
    assert skill_rows.issubset(prompt_rows)


def test_conflict_resolution_prompt_loads() -> None:
    """Conflict prompt is retrievable, has its placeholder and the git tool."""
    prompt = get_prompt(str(PROMPTS_FILE_PATH), _CONFLICT_HEADER)
    assert prompt.strip()
    assert "[conflict_context]" in prompt
    assert "mcp__mcp-workspace__git" in prompt


def test_conflict_resolution_prompt_has_no_shell_or_markers() -> None:
    """Conflict prompt never instructs shell git or outcome markers."""
    prompt = get_prompt(str(PROMPTS_FILE_PATH), _CONFLICT_HEADER)
    assert "REBASE_OUTCOME" not in prompt
    assert "git rebase" not in prompt
    assert "Bash" not in prompt


def test_regression_fix_prompt_loads() -> None:
    """Regression prompt is retrievable, has its placeholders and the git tool."""
    prompt = get_prompt(str(PROMPTS_FILE_PATH), _REGRESSION_HEADER)
    assert prompt.strip()
    for placeholder in (
        "[check_tools]",
        "[test_filter]",
        "[regression_output]",
        "[fix_text]",
        "[shell_ban]",
    ):
        assert placeholder in prompt
    assert "mcp__mcp-workspace__git" in prompt
    assert _TEST_SCOPE in prompt


_COMMAND_CONFIG = """\
[tool.mcp-coder.toolkit]
toolkit = "command"

[tool.mcp-coder.toolkit.command]
{extra}check.standard = [{{ argv = ["npm", "run", "lint"], name = "lint" }}]
test.standard = [{{ argv = ["npm", "test"], name = "unit" }}]
test.unattended = [{{ argv = ["npm", "run", "test:ci"], name = "unit-ci" }}]
"""


def _render(permissions: list[str]) -> str:
    """Render the regression-fix prompt the way ``run_llm_rebase`` does."""
    check_tools, shell_ban = _check_tool_texts(permissions)
    return _build_regression_fix_prompt(
        {
            "check_tools": check_tools,
            "regression_output": "test: unit",
            "fix_text": "FIX OUTPUT: 1 failed",
            "shell_ban": shell_ban,
        }
    )


def _command_project(tmp_path: Path, extra: str = "") -> Path:
    (tmp_path / "mcp-coder.toml").write_text(
        _COMMAND_CONFIG.format(extra=extra), encoding="utf-8"
    )
    return tmp_path


@pytest.fixture
def command_toolkit() -> Iterator[None]:
    """Resolve the toolkit to ``CommandToolkit`` (the autouse fixture says Python)."""
    with patch(
        "mcp_coder.utils.toolkit_runner._toolkit_class", lambda _name: CommandToolkit
    ):
        yield


def test_rendered_prompt_python_toolkit(tmp_path: Path) -> None:
    """``PythonToolkit``: the MCP check tools are named; shell stays banned."""
    prompt = _render(llm_permissions(tmp_path, "claude", "rebase"))
    # Only tools granted at the rebase depth by every mcp-tools-py version.
    for tool in (
        "mcp__mcp-tools-py__run_pytest_check",
        "mcp__mcp-tools-py__run_mypy_check",
    ):
        assert tool in prompt
    assert "no shell commands of any kind" in prompt
    assert "Bash" not in prompt


@pytest.mark.usefixtures("command_toolkit")
def test_rendered_prompt_command_toolkit_claude(tmp_path: Path) -> None:
    """``command`` under Claude: the granted commands, no shell ban."""
    perms = llm_permissions(_command_project(tmp_path), "claude", "rebase")
    prompt = _render(perms)
    assert "`npm run lint`" in prompt
    assert "`npm run test:ci`" in prompt
    assert "`npm test`" not in prompt
    assert "no shell commands" not in prompt
    assert "mcp__mcp-tools-py__" not in prompt


@pytest.mark.usefixtures("command_toolkit")
@pytest.mark.parametrize(
    ("extra", "provider"),
    [('llm_permissions = "none"\n', "claude"), ("", "copilot")],
)
def test_rendered_prompt_without_permissions(
    tmp_path: Path, extra: str, provider: str
) -> None:
    """No grants (``"none"`` or non-Claude): use the output; shell stays banned."""
    perms = llm_permissions(_command_project(tmp_path, extra), provider, "rebase")
    assert not perms
    prompt = _render(perms)
    assert "You cannot re-run the checks; use the output below." in prompt
    assert "no shell commands of any kind" in prompt


def test_rendered_prompt_inlines_fix_text_without_markers() -> None:
    """The check output is inlined; no outcome markers or shell git."""
    prompt = _render([])
    assert "FIX OUTPUT: 1 failed" in prompt
    assert "[fix_text]" not in prompt
    assert _TEST_SCOPE in prompt
    assert "REBASE_OUTCOME" not in prompt
    assert "git rebase" not in prompt


class TestBuildRegressionFixPrompt:
    """Regression prompt: placeholders replaced with the given texts."""

    _KEY = "test: tests/test_x.py::test_new"

    def test_placeholder_replaced_with_text(self) -> None:
        """[regression_output] is fully replaced by the regression text."""
        prompt = _build_regression_fix_prompt({"regression_output": self._KEY})
        assert self._KEY in prompt
        assert "[regression_output]" not in prompt

    def test_filter_text_replaces_placeholder(self) -> None:
        """The filter text takes the placeholder's place."""
        prompt = _build_regression_fix_prompt(
            {"regression_output": self._KEY, "test_filter": "FILTER"}
        )
        assert "[test_filter]" not in prompt
        assert "FILTER" in prompt

    def test_missing_names_remove_placeholders(self) -> None:
        """Placeholders without a replacement render as empty text."""
        prompt = _build_regression_fix_prompt({"regression_output": self._KEY})
        for name in ("check_tools", "test_filter", "fix_text", "shell_ban"):
            assert f"[{name}]" not in prompt
        assert "markers=" not in prompt

    def test_inlined_output_is_not_substituted_again(self) -> None:
        """A placeholder-like string inside the check output stays verbatim."""
        prompt = _build_regression_fix_prompt(
            {"fix_text": "log mentions [shell_ban]", "shell_ban": "BAN; "}
        )
        assert "log mentions [shell_ban]" in prompt
        assert "**Prohibited:** BAN; no staging" in prompt


class TestCheckToolTexts:
    """The check-tool sentence and shell ban follow the permissions."""

    def test_mcp_tools_only(self) -> None:
        """MCP tools are named; the shell ban stays."""
        sentence, ban = _check_tool_texts(["mcp__a", "mcp__b"])
        assert "granted MCP check tools (`mcp__a`, `mcp__b`)" in sentence
        assert ban == "no shell commands of any kind; "

    def test_bash_grants_listed_as_commands(self) -> None:
        """Bash grants render as the exact commands; no shell ban."""
        sentence, ban = _check_tool_texts(["Bash(npm run lint)", "Bash(npm test)"])
        assert "exactly as written: `npm run lint`, `npm test`." in sentence
        assert "MCP" not in sentence
        assert ban == ""

    def test_no_permissions(self) -> None:
        """Nothing granted: use the inlined output; the shell ban stays."""
        sentence, ban = _check_tool_texts([])
        assert sentence == "You cannot re-run the checks; use the output below."
        assert ban == "no shell commands of any kind; "


class TestMarkerFilterText:
    """The unattended filter instruction comes from the toolkit's fragment."""

    @pytest.mark.parametrize("automated", [True, False])
    def test_binding_without_unattended_is_empty(
        self, tmp_path: Path, automated: bool
    ) -> None:
        """A binding without ``test@unattended`` adds no filter text."""
        with (
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_binding",
                return_value=("check@standard",),
            ),
            patch("mcp_coder.workflow_steps.rebase.prompt.load_toolkit") as mock_load,
        ):
            assert _marker_filter_text(tmp_path, automated, []) == ""
        mock_load.assert_not_called()

    def test_manual_entry_with_unattended_returns_fragment(
        self, tmp_path: Path
    ) -> None:
        """The manual ``rebase`` binding requests ``test@unattended`` by default."""
        with (
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_binding",
                return_value=DEFAULT_BINDINGS["rebase"],
            ) as mock_binding,
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.llm_permissions",
                return_value=["mcp"],
            ),
            patch("mcp_coder.workflow_steps.rebase.prompt.load_toolkit"),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_fragment",
                return_value="FRAGMENT",
            ),
        ):
            assert _marker_filter_text(tmp_path, False, ["mcp"]) == "FRAGMENT"
        mock_binding.assert_called_once_with(tmp_path, "rebase")

    def test_automated_returns_unattended_fragment(self, tmp_path: Path) -> None:
        """Automated runs use the ``check_instructions.unattended`` fragment."""
        loaded = MagicMock()
        with (
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_binding",
                return_value=("test@unattended",),
            ),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.llm_permissions",
                return_value=["mcp"],
            ),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.load_toolkit",
                return_value=loaded,
            ) as mock_load,
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_fragment",
                return_value="FRAGMENT",
            ) as mock_fragment,
        ):
            assert _marker_filter_text(tmp_path, True, ["mcp"]) == "FRAGMENT"
        mock_load.assert_called_once_with(tmp_path)
        mock_fragment.assert_called_once_with(loaded, "check_instructions.unattended")

    def test_automated_with_bash_grants_returns_fragment(self, tmp_path: Path) -> None:
        """Granted Bash commands keep the filter instruction."""
        grants = ["Bash(npm test)"]
        with (
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_binding",
                return_value=("test@unattended",),
            ),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.llm_permissions",
                return_value=grants,
            ),
            patch("mcp_coder.workflow_steps.rebase.prompt.load_toolkit"),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_fragment",
                return_value="FRAGMENT",
            ),
        ):
            assert _marker_filter_text(tmp_path, True, grants) == "FRAGMENT"

    def test_dropped_bash_grants_are_empty(self, tmp_path: Path) -> None:
        """Copilot: the toolkit declares Bash grants but the session has none."""
        with (
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_binding",
                return_value=("test@unattended",),
            ),
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.llm_permissions",
                return_value=["Bash(npm test)"],
            ) as mock_perms,
            patch(
                "mcp_coder.workflow_steps.rebase.prompt.get_fragment"
            ) as mock_fragment,
        ):
            assert _marker_filter_text(tmp_path, True, []) == ""
        mock_perms.assert_called_once_with(tmp_path, "claude", "rebase_automated")
        mock_fragment.assert_not_called()
