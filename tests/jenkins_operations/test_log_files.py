"""Tests for mcp_coder.jenkins_operations.log_files."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

from mcp_coder.jenkins_operations import BuildInfo
from mcp_coder.jenkins_operations.log_files import (
    INDEX_COLUMNS,
    INDEX_FILENAME,
    assign_filenames,
    save_log,
    write_index,
)


def _build(
    job_path: str,
    number: int,
    display_name: str = "",
    duration_ms: int | None = 1000,
) -> BuildInfo:
    folder, _, job_name = job_path.rpartition("/")
    return BuildInfo(
        job_path=job_path,
        folder=folder,
        job_name=job_name,
        number=number,
        status="failure",
        timestamp=datetime(2026, 10, 1, 12, 0, tzinfo=UTC),
        duration_ms=duration_ms,
        url=f"https://jenkins.example.com/job/{job_path}/{number}/",
        display_name=display_name,
    )


def test_index_filename() -> None:
    assert INDEX_FILENAME == "index.csv"


def test_assign_filenames_unique_display_names() -> None:
    builds = [_build("A/exec", 9, "proj - #12 - plan - #9"), _build("top", 7)]
    assert assign_filenames(builds) == ["proj - #12 - plan - #9.txt", "top_7.txt"]


def test_assign_filenames_duplicates_fall_back() -> None:
    builds = [
        _build("A/one", 1, "same"),
        _build("A/two", 2, "same"),
        _build("A/three", 3, "unique"),
    ]
    assert assign_filenames(builds) == ["A_one_1.txt", "A_two_2.txt", "unique.txt"]


def test_assign_filenames_empty() -> None:
    assert not assign_filenames([])


def test_write_index_columns_and_rows(tmp_path: Path) -> None:
    builds = [
        _build("A/exec", 9, "proj - #12 - plan - #9"),
        _build("top", 7, duration_ms=None),
    ]
    path = tmp_path / INDEX_FILENAME
    write_index(path, builds, ["first.txt", "second.txt"])
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    assert tuple(rows[0]) == INDEX_COLUMNS
    assert rows[0] == [
        "file",
        "display_name",
        "job_path",
        "number",
        "status",
        "timestamp",
        "duration_ms",
        "url",
    ]
    assert rows[1] == [
        "first.txt",
        "proj - #12 - plan - #9",
        "A/exec",
        "9",
        "failure",
        "2026-10-01T12:00:00+00:00",
        "1000",
        "https://jenkins.example.com/job/A/exec/9/",
    ]
    assert rows[2][0] == "second.txt"
    assert rows[2][6] == ""


def test_save_log_byte_exact(tmp_path: Path) -> None:
    path = tmp_path / "log.txt"
    save_log(path, "a\r\nb\rc\n")
    assert path.read_bytes() == b"a\r\nb\rc\n"


def test_save_log_utf8_and_overwrites(tmp_path: Path) -> None:
    path = tmp_path / "log.txt"
    path.write_text("old content that is longer", encoding="utf-8")
    save_log(path, "log ✓")
    assert path.read_bytes() == "log ✓".encode()
