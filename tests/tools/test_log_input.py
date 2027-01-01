"""Tests for the shared log reading rules in ``tools/_log_input.py``."""

import importlib
from pathlib import Path

import pytest

_log_input = importlib.import_module("_log_input")


def test_nothing_added_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    with _log_input.Skipped() as skipped:
        pass

    assert skipped.count(expected=False) == 0
    assert skipped.count(expected=True) == 0
    assert skipped.reasons(expected=False) == ""
    assert capsys.readouterr() == ("", "")


def test_counts_and_reasons_over_several_files(
    capsys: pytest.CaptureFixture[str],
) -> None:
    skipped = _log_input.Skipped()
    skipped.add("invalid JSON", Path("a.jsonl"))
    skipped.add("not a JSON object", Path("b.jsonl"))
    skipped.add("invalid JSON", Path("b.jsonl"))

    skipped.report()

    assert skipped.count(expected=False) == 3
    assert skipped.reasons(expected=False) == "invalid JSON: 2, not a JSON object: 1"
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "Warning: 3 line(s) left out (invalid JSON: 2, not a JSON object: 1)"
        " in a.jsonl, b.jsonl\n"
    )


def test_five_names_then_and_n_more(capsys: pytest.CaptureFixture[str]) -> None:
    skipped = _log_input.Skipped()
    for number in range(7):
        skipped.add("invalid JSON", Path(f"{number}.jsonl"))

    skipped.report()

    assert capsys.readouterr().err.endswith(
        " in 0.jsonl, 1.jsonl, 2.jsonl, 3.jsonl, 4.jsonl, and 2 more\n"
    )


def test_names_come_without_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    skipped = _log_input.Skipped()
    skipped.add("invalid JSON", tmp_path / "a.jsonl")

    skipped.report()

    err = capsys.readouterr().err
    assert err.endswith(" in a.jsonl\n")
    assert str(tmp_path) not in err


def test_warnings_come_before_notes(capsys: pytest.CaptureFixture[str]) -> None:
    skipped = _log_input.Skipped()
    skipped.add("no rate-limit headers", Path("a.log"), expected=True)
    skipped.add("invalid JSON", Path("b.log"))

    skipped.report()

    assert skipped.count(expected=True) == 1
    assert skipped.reasons(expected=True) == "no rate-limit headers: 1"
    assert capsys.readouterr().err == (
        "Warning: 1 line(s) left out (invalid JSON: 1) in b.log\n"
        "Note: 1 line(s) left out (no rate-limit headers: 1) in a.log\n"
    )


def test_a_file_is_counted_once(capsys: pytest.CaptureFixture[str]) -> None:
    skipped = _log_input.Skipped()
    skipped.add("PermissionError", Path("a.txt"), kind="file")
    skipped.add("PermissionError", Path("a.txt"), kind="file")

    skipped.report()

    assert skipped.count(expected=False) == 1
    assert capsys.readouterr().err == (
        "Warning: 1 file(s) left out (PermissionError: 1) in a.txt\n"
    )


def test_early_return_from_with_block_reports(
    capsys: pytest.CaptureFixture[str],
) -> None:
    def run() -> int:
        with _log_input.Skipped() as skipped:
            skipped.add("invalid JSON", Path("a.jsonl"))
            return 1

    assert run() == 1
    assert capsys.readouterr().err.startswith("Warning: 1 line(s) left out")


def test_json_objects_keeps_unicode_line_separator_in_one_line() -> None:
    skipped = _log_input.Skipped()
    text = '{"a": "x\u2028y"}\n'

    objects = list(_log_input.json_objects(text, Path("a.jsonl"), skipped))

    assert objects == [{"a": "x\u2028y"}]
    assert skipped.count(expected=False) == 0


def test_json_objects_ignores_blank_lines() -> None:
    skipped = _log_input.Skipped()
    text = '\n{"a": 1}\r\n   \n\n{"b": 2}\n'

    objects = list(_log_input.json_objects(text, Path("a.jsonl"), skipped))

    assert objects == [{"a": 1}, {"b": 2}]
    assert skipped.count(expected=False) == 0


def test_json_objects_counts_bad_lines_without_printing_content(
    capsys: pytest.CaptureFixture[str],
) -> None:
    skipped = _log_input.Skipped()
    text = '{"secret": \n["secret"]\n"secret"\n{"a": 1}\n'

    objects = list(_log_input.json_objects(text, Path("a.jsonl"), skipped))
    skipped.report()

    assert objects == [{"a": 1}]
    assert skipped.reasons(expected=False) == "invalid JSON: 1, not a JSON object: 2"
    assert "secret" not in capsys.readouterr().err


def test_read_text_replaces_invalid_utf8(tmp_path: Path) -> None:
    path = tmp_path / "a.log"
    path.write_bytes(b"ok \xff end\n")
    skipped = _log_input.Skipped()

    assert _log_input.read_text(path, skipped) == "ok \ufffd end\n"
    assert skipped.count(expected=False) == 0


def test_read_text_records_unreadable_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(_path: Path) -> bytes:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    skipped = _log_input.Skipped()

    assert _log_input.read_text(Path("a.log"), skipped) is None
    skipped.report()

    assert capsys.readouterr().err == (
        "Warning: 1 file(s) left out (PermissionError: 1) in a.log\n"
    )
