"""Tests for .mcp.json validation and the MCP CONFIG WARNINGS section of verify."""

import json
import logging
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.cli.commands.verify.mcp import (
    _DropUnexpandedWarnings,
    _validate_mcp_config,
)

from .conftest import (
    _github_ok_default,
    _mcp_servers_ok,
    _mlflow_not_installed,
    fake_probes,
    run_verify,
)


class TestMcpConfigWarnings:
    """Tests for ``_validate_mcp_config`` parser and rendered warnings section."""

    def test_valid_non_empty_servers(self, tmp_path: Path) -> None:
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps({"mcpServers": {"srv": {"env": {"PATH": "/usr/bin"}}}}),
            encoding="utf-8",
        )
        assert _validate_mcp_config(str(p)) == (True, "well-formed", [])

    def test_empty_servers_returns_warn(self, tmp_path: Path) -> None:
        p = tmp_path / ".mcp.json"
        p.write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")
        ok, message, warnings = _validate_mcp_config(str(p))
        assert ok is None
        assert warnings == []
        assert "no servers" in message

    def test_unparseable_json_hard_fails(self, tmp_path: Path) -> None:
        """Malformed JSON is a hard fail (the old silent swallow is fixed)."""
        p = tmp_path / ".mcp.json"
        p.write_text("{not json", encoding="utf-8")
        ok, message, warnings = _validate_mcp_config(str(p))
        assert ok is False
        assert warnings == []
        assert "invalid JSON" in message

    def test_missing_file_hard_fails(self, tmp_path: Path) -> None:
        """A missing file surfaces as an OSError -> hard fail (not swallowed)."""
        ok, _message, warnings = _validate_mcp_config(str(tmp_path / "nope.json"))
        assert ok is False
        assert warnings == []

    def test_mcpservers_not_an_object_hard_fails(self, tmp_path: Path) -> None:
        p = tmp_path / ".mcp.json"
        p.write_text(json.dumps({"mcpServers": []}), encoding="utf-8")
        ok, message, warnings = _validate_mcp_config(str(p))
        assert ok is False
        assert warnings == []
        assert "mcpServers" in message

    @pytest.mark.parametrize("payload", ["[]", "42", '"foo"'])
    def test_top_level_not_an_object_hard_fails(
        self, tmp_path: Path, payload: str
    ) -> None:
        """Valid JSON whose top level is not an object must not crash on .get."""
        p = tmp_path / ".mcp.json"
        p.write_text(payload, encoding="utf-8")
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is False
        assert warnings == []

    def test_unresolved_placeholder_found(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("MCPC_TEST_A", raising=False)
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps(
                {"mcpServers": {"srv": {"env": {"PYTHONPATH": "${MCPC_TEST_A}/src"}}}}
            ),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == [("srv / PYTHONPATH", "${MCPC_TEST_A} not set")]

    def test_placeholder_resolved_via_env_vars(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("MCPC_TEST_A", raising=False)
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps(
                {"mcpServers": {"srv": {"env": {"PYTHONPATH": "${MCPC_TEST_A}/src"}}}}
            ),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(
            str(p), env_vars={"MCPC_TEST_A": "x"}
        )
        assert ok is True
        assert warnings == []

    def test_placeholder_resolved_via_os_environ(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("MCPC_TEST_A", "x")
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps(
                {"mcpServers": {"srv": {"env": {"PYTHONPATH": "${MCPC_TEST_A}/src"}}}}
            ),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == []

    def test_default_syntax_counts_as_resolved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("MCPC_TEST_A", raising=False)
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps({"mcpServers": {"srv": {"env": {"X": "${MCPC_TEST_A:-d}"}}}}),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == []

    def test_non_dict_env_skipped(self, tmp_path: Path) -> None:
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps({"mcpServers": {"srv": {"env": ["x"]}}}),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == []

    def test_no_placeholders_returns_no_warnings(self, tmp_path: Path) -> None:
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps({"mcpServers": {"srv": {"env": {"PATH": "/usr/bin"}}}}),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == []

    def test_multiple_servers_multiple_vars(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for name in ("MCPC_TEST_A", "MCPC_TEST_B", "MCPC_TEST_C"):
            monkeypatch.delenv(name, raising=False)
        p = tmp_path / ".mcp.json"
        p.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "srv-a": {
                            "env": {
                                "PYTHONPATH": "${MCPC_TEST_A}/src",
                                "BOTH": "${MCPC_TEST_A};${MCPC_TEST_B}",
                            }
                        },
                        "srv-b": {"env": {"LIBPATH": "${MCPC_TEST_C}\\Lib\\"}},
                    }
                }
            ),
            encoding="utf-8",
        )
        ok, _message, warnings = _validate_mcp_config(str(p))
        assert ok is True
        assert warnings == [
            ("srv-a / PYTHONPATH", "${MCPC_TEST_A} not set"),
            ("srv-a / BOTH", "${MCPC_TEST_A}, ${MCPC_TEST_B} not set"),
            ("srv-b / LIBPATH", "${MCPC_TEST_C} not set"),
        ]

    def test_section_omitted_when_clean(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """When ``.mcp.json`` has no placeholders, section is omitted."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(
            json.dumps({"mcpServers": {"srv": {"env": {"PATH": "/usr/bin"}}}}),
            encoding="utf-8",
        )
        probes = fake_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
        )

        run_verify(probes, project_dir=str(tmp_path), mcp_config=str(mcp_json))
        output = capsys.readouterr().out
        assert "MCP CONFIG WARNINGS" not in output

    def test_section_rendered_when_findings(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Section header and finding row are printed when unresolved vars exist."""
        monkeypatch.delenv("MCPC_TEST_A", raising=False)
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "mcp-tools-py": {"env": {"PYTHONPATH": "${MCPC_TEST_A}/src"}}
                    }
                }
            ),
            encoding="utf-8",
        )
        probes = fake_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
        )

        run_verify(probes, project_dir=str(tmp_path), mcp_config=str(mcp_json))
        output = capsys.readouterr().out
        assert "MCP CONFIG WARNINGS" in output
        assert "mcp-tools-py / PYTHONPATH" in output
        assert "${MCPC_TEST_A} not set" in output

    def test_log_filter_suppresses_unexpanded_warning(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The scoped log filter drops 'unexpanded variable' records from stdout."""
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(json.dumps({"mcpServers": {}}), encoding="utf-8")

        def _emit_warning_then_return(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
            logging.getLogger("langchain_mcp_adapters").warning(
                "env['PYTHONPATH'] contains unexpanded variable reference: 'X'"
            )
            return _mcp_servers_ok()

        probes = fake_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(side_effect=_emit_warning_then_return),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
        )

        handler = logging.StreamHandler()
        lc_logger = logging.getLogger("langchain_mcp_adapters")
        lc_logger.addHandler(handler)
        try:
            run_verify(probes, project_dir=str(tmp_path), mcp_config=str(mcp_json))
        finally:
            lc_logger.removeHandler(handler)

        captured = capsys.readouterr()
        combined = captured.out + captured.err
        assert "unexpanded variable" not in combined

        # Filter is removed after verify returns: ensure no lingering filter.
        assert not any(
            isinstance(f, _DropUnexpandedWarnings) for f in lc_logger.filters
        )


class TestMcpConfigWarningsDynamicWidth:
    """Tests for per-section dynamic label width in MCP CONFIG WARNINGS."""

    def test_long_label_widens_section_value_column(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A long label widens the section's value column; rows align consistently."""
        from .conftest import _LABEL_WIDTH, _MARKER_SLOT_WIDTH

        monkeypatch.delenv("VAR_A", raising=False)
        monkeypatch.delenv("VAR_B", raising=False)

        long_server = "langchain-mcp-adapters"
        short_server = "srv"
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        long_server: {"env": {"PYTHONPATH": "${VAR_A}/src"}},
                        short_server: {"env": {"X": "${VAR_B}"}},
                    }
                }
            ),
            encoding="utf-8",
        )
        probes = fake_probes(
            verify_github=MagicMock(return_value=_github_ok_default()),
            verify_mlflow=MagicMock(return_value=_mlflow_not_installed()),
            verify_mcp_servers=MagicMock(return_value=_mcp_servers_ok()),
            resolve_mcp_config_path=MagicMock(return_value=str(mcp_json)),
        )

        run_verify(probes, project_dir=str(tmp_path), mcp_config=str(mcp_json))

        output = capsys.readouterr().out
        lines = output.splitlines()
        long_label = f"{long_server} / PYTHONPATH"
        short_label = f"{short_server} / X"
        long_line = next(line for line in lines if long_label in line)
        short_line = next(line for line in lines if short_label in line)

        # All rows in this section align at the same value column.
        assert long_line.index("${VAR_A}") == short_line.index("${VAR_B}")

        # That column equals 2 + max_label_len + 1 + _MARKER_SLOT_WIDTH + 1.
        section_label_width = max(_LABEL_WIDTH, len(long_label))
        expected_col = 2 + section_label_width + 1 + _MARKER_SLOT_WIDTH + 1
        assert long_line.index("${VAR_A}") == expected_col
