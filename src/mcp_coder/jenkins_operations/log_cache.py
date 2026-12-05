"""Cache of Jenkins console logs for finished builds.

A finished build's log no longer changes, so it is fetched once and then read
from disk. Rules:

- Running builds are never cached: their log still grows.
- Files are deleted only when the cache opens, once older than ``MAX_AGE``.
  A long-running process therefore cleans up on its next restart.
- Writes are atomic (temp file, then ``os.replace``) because hub threads and
  separate watch processes share the folder; a reader never sees half a log.
- On Windows, ``os.replace`` raises ``PermissionError`` while another process
  has the target open or is replacing it. That writer stored the same log,
  so the error counts as success and the temp file is removed. A file that
  can't be deleted during cleanup is skipped. Any ``OSError`` on read is a
  miss, and a failed write never fails the read.
"""

import logging
import os
import time
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from mcp_coder.utils.user_app_data import get_user_app_data_dir

from .log_files import save_log

logger = logging.getLogger(__name__)

CACHE_DIR_NAME = "jenkins_logs"
MAX_AGE = timedelta(days=14)


class LogCache:
    """Console logs of finished builds, one file per job path and build number."""

    def __init__(self, root: Path) -> None:
        """Open the cache and delete files older than ``MAX_AGE``.

        Nothing is created here; the folder is created on the first write.

        Args:
            root: Folder holding the cached logs
        """
        self.root = root
        cutoff = time.time() - MAX_AGE.total_seconds()
        if not root.is_dir():
            return
        for file in root.iterdir():
            try:
                if file.stat().st_mtime < cutoff:
                    file.unlink()
            except OSError:
                # Locked by another process (PermissionError) or already gone.
                continue

    def path(self, job_path: str, number: int) -> Path:
        """Return the cache file of one build.

        The job path is percent-encoded with no safe characters, so ``A/B``
        and ``A_B`` map to different files and the name has no separators.

        Args:
            job_path: Jenkins job path, e.g. ``Folder/Job``
            number: Build number

        Returns:
            File path under the cache root
        """
        return self.root / f"{quote(job_path, safe='')}_{number}.txt"

    def get(
        self,
        job_path: str,
        number: int,
        finished: bool,
        fetch: Callable[[str, int], str],
    ) -> str:
        """Return a build's console log, from the cache when possible.

        Args:
            job_path: Jenkins job path
            number: Build number
            finished: Whether the build has finished; running builds are
                always fetched and never stored
            fetch: Downloads the log, called as ``fetch(job_path, number)``

        Returns:
            The console log text, exactly as ``fetch`` returned it
        """
        if not finished:
            return fetch(job_path, number)
        path = self.path(job_path, number)
        try:
            with path.open(encoding="utf-8", newline="") as f:
                return f.read()
        except (OSError, UnicodeDecodeError):
            pass  # FileNotFoundError is the normal miss
        text = fetch(job_path, number)
        self._write(path, text)
        return text

    def _write(self, path: Path, text: str) -> None:
        """Store ``text`` atomically; log and ignore any failure."""
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
            save_log(tmp, text)
            try:
                os.replace(tmp, path)
            except PermissionError:
                # Another writer holds or just replaced the file.
                tmp.unlink(missing_ok=True)
        except (OSError, UnicodeEncodeError) as exc:
            logger.debug("Could not cache console log %s: %s", path, exc)


def open_log_cache() -> LogCache:
    """Return the cache under ~/.mcp_coder/jenkins_logs.

    Returns:
        The opened cache; old files are already deleted
    """
    return LogCache(get_user_app_data_dir("mcp_coder") / CACHE_DIR_NAME)
