"""ENVIRONMENT section of the verify command."""

import os
import sys
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError

from ....utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder, hint_row

_ENVIRONMENT_PACKAGES: tuple[str, ...] = (
    "mcp-coder",
    "mcp-coder-utils",
    "mcp-tools-py",
    "mcp-workspace",
)
# Packages behind an extra: missing is a warning, not an error
_OPTIONAL_PACKAGES: frozenset[str] = frozenset({"mcp-tools-py"})
# The extra that installs the optional packages above
_PYTHON_EXTRA = "mcp-coder[python]"


def _print_environment_section(
    out: SectionBuilder, *, package_version: Callable[[str], str]
) -> None:
    """Print the ENVIRONMENT section (Python info, TLS/proxy, 4 package versions).

    Uses ``sys``, ``os.environ``, ``importlib.metadata``. Opens and closes the
    section on *out*.

    Args:
        out: Builder the section is rendered through.
        package_version: Returns an installed package's version, raising
            ``PackageNotFoundError`` when missing.
    """
    # Lazy, like the test-prompt failure branch in verify/command.py: _exceptions keeps
    # its httpx / openai / anthropic / google.genai imports behind try/except
    # ImportError, so this is safe without the langchain extras installed.
    from ....llm.providers.langchain._exceptions import (  # noqa: PLC0415  # provider loading
        _proxy_configured,
    )

    out.open("ENVIRONMENT")
    python_version = (
        f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    )
    out.add(Row("Python version", "", python_version))
    out.add(Row("Executable", "", sys.executable))
    virtualenv = sys.prefix if sys.prefix != sys.base_prefix else "(none)"
    out.add(Row("Virtualenv", "", virtualenv))
    pythonpath = os.environ.get("PYTHONPATH") or "(not set)"
    out.add(Row("PYTHONPATH", "", pythonpath))
    # Boolean only: the proxy URL may embed credentials.
    proxy = "configured (HTTPS_PROXY/HTTP_PROXY)" if _proxy_configured() else "none"
    out.add(
        Row(
            "TLS / proxy",
            "",
            f"SSL context: truststore (OS certificate store); proxy: {proxy}",
        )
    )
    out.add("")
    for pkg in _ENVIRONMENT_PACKAGES:
        try:
            value = package_version(pkg)
            out.add(Row(pkg, "", value))
        except PackageNotFoundError:
            if pkg in _OPTIONAL_PACKAGES:
                out.add(Row(pkg, STATUS_SYMBOLS["warning"], "not installed (optional)"))
                out.add(hint_row(f'-> pip install "{_PYTHON_EXTRA}"'))
            else:
                # Exit-neutral: a missing required package is reported, not
                # counted (the sections that need it fail on their own).
                out.add(Row(pkg, STATUS_SYMBOLS["warning"], "not installed"))
    out.close()
