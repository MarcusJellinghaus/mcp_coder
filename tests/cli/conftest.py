"""Shared fixtures for CLI tests."""

from pathlib import Path
from typing import Any

import pytest

# Note: labels_config_path fixture is defined in tests/conftest.py


@pytest.fixture
def full_labels_config(labels_config_path: Path) -> dict[str, Any]:
    """Load labels configuration from actual config file.

    Args:
        labels_config_path: Path to labels.json from conftest fixture

    Returns:
        Dict with 'workflow_labels' matching the structure from config/labels.json
    """
    from mcp_coder.config.label_config import load_labels_config

    return load_labels_config(labels_config_path)
