"""Files written when downloading Jenkins console logs.

Log filenames per build, the ``index.csv`` listing downloaded builds, and a
byte-exact log writer.
"""

import csv
from pathlib import Path

from .builds import log_filename
from .models import BuildInfo

INDEX_FILENAME = "index.csv"
INDEX_COLUMNS: tuple[str, ...] = (
    "file",
    "display_name",
    "job_path",
    "number",
    "status",
    "timestamp",
    "duration_ms",
    "url",
)


def assign_filenames(builds: list[BuildInfo]) -> list[str]:
    """Pick a unique log filename per build.

    Display-name filenames that would repeat fall back to the job path and
    build number, which are unique.

    Args:
        builds: Builds in download order

    Returns:
        Filenames, one per build, same order
    """
    names = [log_filename(b.job_path, b.number, b.display_name) for b in builds]
    return [
        name if names.count(name) == 1 else log_filename(b.job_path, b.number)
        for name, b in zip(names, builds, strict=True)
    ]


def write_index(path: Path, builds: list[BuildInfo], filenames: list[str]) -> None:
    """Write the CSV index of downloaded logs.

    Args:
        path: CSV file to write
        builds: Downloaded builds
        filenames: Log filename per build, same order
    """
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(INDEX_COLUMNS)
        for name, b in zip(filenames, builds, strict=True):
            writer.writerow(
                (
                    name,
                    b.display_name,
                    b.job_path,
                    b.number,
                    b.status,
                    b.timestamp.isoformat(),
                    "" if b.duration_ms is None else b.duration_ms,
                    b.url,
                )
            )


def save_log(path: Path, text: str) -> None:
    """Write a console log as UTF-8 without translating line endings.

    ``newline=""`` keeps CRLF from becoming CR CR LF on Windows and keeps
    lone CR characters.

    Args:
        path: File to write; overwritten if it exists
        text: Console log text
    """
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)
