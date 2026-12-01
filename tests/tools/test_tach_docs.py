"""Unit tests for tools/tach_docs.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_TOOL_PY = Path(__file__).resolve().parents[2] / "tools" / "tach_docs.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("tach_docs", _TOOL_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tach_docs = _load()


@pytest.fixture(name="out_dir")
def fixture_out_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the script's repo root at tmp_path; return its output directory."""
    monkeypatch.setattr(tach_docs, "__file__", str(tmp_path / "tools" / "tach_docs.py"))
    return tmp_path / "docs" / "architecture" / "dependencies"


def test_main_writes_no_crlf_bytes(
    out_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Generated HTML has LF-only bytes even if the generators emit CRLF."""
    monkeypatch.setattr(tach_docs, "get_mermaid_diagram", lambda: "graph")
    monkeypatch.setattr(
        tach_docs,
        "generate_graph_html",
        lambda _diagram: "<html>\r\ngraph\r\n</html>\r\n",
    )
    monkeypatch.setattr(tach_docs, "get_dependency_report", lambda _module: "report")
    monkeypatch.setattr(
        tach_docs,
        "generate_report_html",
        lambda _reports: "<html>\r\nreport\r\n</html>\r\n",
    )

    assert tach_docs.main() == 0

    for name in ("dependency_graph.html", "dependency_report.html"):
        assert b"\r" not in (out_dir / name).read_bytes()


def test_main_fails_on_empty_diagram(
    out_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A blank tach diagram fails the run and writes no graph file."""
    monkeypatch.setattr(tach_docs, "get_mermaid_diagram", lambda: "  ")
    monkeypatch.setattr(tach_docs, "get_dependency_report", lambda _module: "report")

    assert tach_docs.main() == 1

    assert not (out_dir / "dependency_graph.html").exists()


def test_main_fails_on_tach_error_and_shows_output(
    out_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A failing tach call fails the run, prints tach's output, writes nothing."""

    def _raise() -> str:
        raise tach_docs.subprocess.CalledProcessError(
            1,
            ["tach", "show"],
            output="tach stdout msg",
            stderr="tach stderr msg",
        )

    monkeypatch.setattr(tach_docs, "get_mermaid_diagram", _raise)

    assert tach_docs.main() == 1

    captured = capsys.readouterr()
    combined = captured.out + captured.err
    assert "tach stdout msg" in combined
    assert "tach stderr msg" in combined
    assert not (out_dir / "dependency_graph.html").exists()


def test_generate_graph_html_inserts_diagram() -> None:
    """The diagram is inserted verbatim and template braces are rendered."""
    diagram = "graph TD\n    a --> b"

    html = tach_docs.generate_graph_html(diagram)

    assert diagram in html
    assert "{{" not in html
    assert "tach_check" not in html
