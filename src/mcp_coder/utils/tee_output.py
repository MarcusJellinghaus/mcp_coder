"""Copy stdout to a file while a block runs.

The file is created exclusively, so two runs never share a file and a restart
never replays old output. Missing parent folders are created.
"""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO, cast


class Tee:
    """Write to a stream and to a copy file."""

    def __init__(self, stream: TextIO, copy: TextIO) -> None:
        self.stream = stream
        self.copy = copy

    def write(self, text: str) -> int:
        """Write to the copy, then to the stream.

        Args:
            text: Text to write

        Returns:
            The stream's character count
        """
        self.copy.write(text)
        return self.stream.write(text)

    def flush(self) -> None:
        """Flush both, so a follower sees each line as it is printed."""
        self.stream.flush()
        self.copy.flush()


@contextmanager
def tee_output(output: Path) -> Iterator[None]:
    """Copy stdout to a new file while the block runs.

    An existing ``output`` raises FileExistsError from ``open``; nothing is
    written then.

    Args:
        output: File to create; missing parent folders are created

    Yields:
        Nothing; sys.stdout is the Tee inside the block and restored after it
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    copy = open(output, "x", encoding="utf-8")  # noqa: SIM115  # pylint: disable=consider-using-with
    stdout = sys.stdout
    sys.stdout = cast(TextIO, Tee(stdout, copy))
    try:
        yield
    finally:
        sys.stdout = stdout
        copy.close()
