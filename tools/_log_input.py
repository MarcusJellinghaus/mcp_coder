"""Reading rules shared by the log analysis tools.

A reader records everything it cannot use in a ``Skipped``, which prints one
summary per run to stderr. The summary names files and reasons, never line
content, because logs can hold secrets.

Standard library only: the tools must run without a working venv.
"""

import json
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_MAX_NAMES = 5


class Skipped:
    """What a run left out of its input, reported on leaving a ``with`` block."""

    def __init__(self) -> None:
        self._counts: Counter[tuple[bool, str, str]] = Counter()
        self._paths: dict[tuple[bool, str], dict[Path, None]] = {}

    def add(
        self, reason: str, path: Path, *, kind: str = "line", expected: bool = False
    ) -> None:
        """Record one left-out item of ``path``.

        Args:
            reason: Why it was left out; must not contain input content.
            path: The file it came from.
            kind: ``"line"``, ``"file"`` or ``"turn"``. A file counts once,
                however often it is read.
            expected: True for input that is left out by design (a note), False
                for input that should have been readable (a warning).
        """
        if kind == "file" and any(
            path in self._paths.get((flag, kind), {}) for flag in (False, True)
        ):
            return
        self._counts[(expected, kind, reason)] += 1
        self._paths.setdefault((expected, kind), {})[path] = None

    def count(self, *, expected: bool, kind: str | None = None) -> int:
        """Return the number of items left out, of one kind or of all."""
        return sum(
            n
            for key, n in self._counts.items()
            if key[0] == expected and kind in (None, key[1])
        )

    def reasons(self, *, expected: bool) -> str:
        """Return the reasons with their counts, e.g. ``"invalid JSON: 2"``."""
        return self._format_reasons(expected, None)

    def _format_reasons(self, expected: bool, kind: str | None) -> str:
        totals: Counter[str] = Counter()
        for (flag, item_kind, reason), n in self._counts.items():
            if flag == expected and kind in (None, item_kind):
                totals[reason] += n
        return ", ".join(f"{reason}: {n}" for reason, n in totals.items())

    def report(self) -> None:
        """Print one line per group to stderr, warnings before notes."""
        for expected, kind in sorted(self._paths, key=lambda group: group[0]):
            label = "Note" if expected else "Warning"
            total = sum(
                n for key, n in self._counts.items() if key[:2] == (expected, kind)
            )
            paths = list(self._paths[(expected, kind)])
            names = [path.name for path in paths[:_MAX_NAMES]]
            if len(paths) > _MAX_NAMES:
                names.append(f"and {len(paths) - _MAX_NAMES} more")
            print(
                f"{label}: {total} {kind}(s) left out "
                f"({self._format_reasons(expected, kind)}) in {', '.join(names)}",
                file=sys.stderr,
            )

    def __enter__(self) -> "Skipped":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.report()


def read_text(path: Path, skipped: Skipped) -> str | None:
    """Read ``path`` as UTF-8, replacing invalid bytes.

    Returns:
        The text, or None for a file that cannot be read (recorded in
        ``skipped``).
    """
    try:
        return path.read_bytes().decode("utf-8", errors="replace")
    except OSError as exc:
        skipped.add(type(exc).__name__, path, kind="file")
        return None


def json_objects(text: str, path: Path, skipped: Skipped) -> Iterator[dict[str, Any]]:
    """Yield the JSON object of each line of a JSON Lines text.

    Lines end at a line feed only: ``str.splitlines`` would also split at characters
    such as U+2028, which are valid inside a JSON string. Blank lines are
    ignored; broken and non-object lines are recorded in ``skipped``.
    """
    for line in text.split("\n"):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            skipped.add("invalid JSON", path)
            continue
        if not isinstance(value, dict):
            skipped.add("not a JSON object", path)
            continue
        yield value
