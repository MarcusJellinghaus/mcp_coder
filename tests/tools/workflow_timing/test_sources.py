"""Tests for the Jenkins artifact access in ``_sources``."""

import importlib
from unittest.mock import MagicMock

# The tool modules live in tools/workflow_timing (put on sys.path by conftest.py);
# import them by name at runtime, as the scripts do.
_sources = importlib.import_module("_sources")


def test_artifact_text_decodes_utf8_and_replaces_invalid_bytes() -> None:
    client = MagicMock()
    client.download_artifact.return_value = b"ok \xff\n"

    text = _sources.artifact_text(client, "A/Executor", 7, "repo/logs/x.log")

    assert text == "ok �\n"
    client.download_artifact.assert_called_once_with("A/Executor", 7, "repo/logs/x.log")
