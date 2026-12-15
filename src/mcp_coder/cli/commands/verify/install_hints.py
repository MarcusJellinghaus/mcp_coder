"""Install hints for the verify command's INSTALL INSTRUCTIONS section."""

from typing import Any

from ....utils.verify_render import SectionBuilder


def _collect_install_hints(result: dict[str, Any]) -> list[str]:
    """Collect install_hint values from failed entries in a verification result.

    Args:
        result: Verification result dict from a domain verify function.

    Returns:
        List of install hint strings from failed entries.
    """
    hints: list[str] = []
    for _key, entry in result.items():
        if isinstance(entry, dict) and not entry.get("ok") and "install_hint" in entry:
            hints.append(entry["install_hint"])
    return hints


def _install_instructions(hints: list[str]) -> str | None:
    """Return the INSTALL INSTRUCTIONS line for the pip hints, or None if there are none.

    Specs from hints starting with ``pip install`` are joined into one
    command, each named once in first-seen order; other hints are ignored.

    Args:
        hints: Install hint strings, e.g. from ``_collect_install_hints``.

    Returns:
        The indented ``pip install ...`` line, or None when no hint is a pip hint.
    """
    specs = dict.fromkeys(
        h.removeprefix("pip install ") for h in hints if h.startswith("pip install")
    )
    if not specs:
        return None
    return "  pip install " + " ".join(specs)


def print_install_instructions(
    results: list[dict[str, Any]], out: SectionBuilder
) -> None:
    """Print INSTALL INSTRUCTIONS for the pip hints in *results*; nothing if none.

    Args:
        results: Verification results whose failed entries may carry hints.
        out: Builder the section is written through.
    """
    hints = [hint for result in results for hint in _collect_install_hints(result)]
    line = _install_instructions(hints)
    if line:
        out.section("INSTALL INSTRUCTIONS", [line])
