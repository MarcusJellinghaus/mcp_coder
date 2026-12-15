"""LLM PROVIDER sections of the verify command."""

import argparse
import os
from collections.abc import Callable
from typing import Any

from ....utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder, hint_row
from .formatting import _format_section
from .probes import VerifyProbes

# Provider-selection env var, and the exact ``source`` string resolve_llm_method
# reports when it is the one that won.
_PROVIDER_ENV_VAR: str = "MCP_CODER_LLM_PROVIDER"
_PROVIDER_ENV_SOURCE: str = f"env {_PROVIDER_ENV_VAR}"
# Exit-neutral LangChain failure: the --check-models listing is informational.
_LANGCHAIN_WARN_KEYS: frozenset[str] = frozenset({"available_models"})


def print_llm_provider_sections(
    args: argparse.Namespace,
    active_provider: str,
    source: str,
    mcp_config: str | None,
    probes: VerifyProbes,
    out: SectionBuilder,
) -> dict[str, Any] | None:
    """Print LLM PROVIDER and, for LangChain, EFFECTIVE CONFIG and DETAILS.

    LLM PROVIDER closes before the slow ``verify_langchain`` call so it
    streams.

    Args:
        args: Command line arguments (``check_models``).
        active_provider: The resolved LLM provider.
        source: Where *active_provider* came from.
        mcp_config: Resolved ``.mcp.json`` path, or None.
        probes: Supplies ``verify_langchain`` and ``load_langchain_config``.
        out: Builder the sections are written through.

    Returns:
        The LangChain result when LangChain is the active provider, else None.
    """
    symbols = STATUS_SYMBOLS
    out.open("LLM PROVIDER")
    out.add(
        Row("Active provider", symbols["success"], f"{active_provider} (from {source})")
    )
    # The env var no longer silently wins over --llm-method, so an exported but
    # overridden value would otherwise leave no trace at all. When it IS the
    # source the row above already says so — add nothing. Exit-neutral.
    env_provider = os.environ.get(_PROVIDER_ENV_VAR)
    if env_provider and source != _PROVIDER_ENV_SOURCE:
        out.add(
            Row(
                _PROVIDER_ENV_VAR,
                symbols["warning"],
                f"set to '{env_provider}' but overridden by {source} "
                f"— using '{active_provider}'",
            )
        )

    if active_provider != "langchain":
        out.add("  (uses Claude CLI — see Basic Verification above)")
        _print_langchain_readiness_warning(
            symbols, out, load_config=probes.load_langchain_config
        )
        out.close()
        return None

    # Close before the slow verify_langchain call so the section streams.
    out.close()
    langchain_result = probes.verify_langchain(
        check_models=getattr(args, "check_models", False),
        mcp_config_path=mcp_config,
    )
    # Printing only: the rows are already built and their sources already
    # resolved, so this layer needs no access to the private llm helpers.
    # The empty marker is what renders the block without status symbols.
    effective_config = langchain_result.get("effective_config")
    if effective_config:
        out.section(
            "EFFECTIVE CONFIG",
            [Row(label, "", value) for label, value in effective_config],
        )
    out.section(
        "LLM PROVIDER DETAILS",
        _format_section(langchain_result, symbols, warn_keys=_LANGCHAIN_WARN_KEYS),
    )
    return langchain_result


def _print_langchain_readiness_warning(
    symbols: dict[str, str],
    out: SectionBuilder,
    *,
    load_config: Callable[[], dict[str, Any]],
) -> None:
    """Warn (exit-neutral) when the configured langchain backend module is missing.

    Runs for non-langchain providers only — its single call site is the
    else-branch of the langchain gate in ``execute_verify``, where
    ``verify_langchain`` would otherwise report nothing. Prints nothing when
    langchain is not configured, or when a known backend's module is
    installed. Builds no result dict — it only adds rows, so it can never
    affect the exit code.

    Args:
        symbols: Status-symbol map (e.g. ``STATUS_SYMBOLS``) supplying the
            ``"warning"`` marker for the emitted row.
        out: Builder the row and its hint are added to.
        load_config: Returns the ``[llm.langchain]`` config.
    """
    from ....llm.providers.langchain._product import (  # noqa: PLC0415  # provider loading
        BACKEND_EXTRAS,
    )
    from ....llm.providers.langchain._provider_checks import (  # noqa: PLC0415  # provider loading
        _BACKEND_PACKAGES,
        _check_package_installed,
    )

    backend = load_config().get("backend")
    if not backend:
        return  # not configured → note only
    pkg = _BACKEND_PACKAGES.get(backend)
    hint: str | None
    if pkg is None:  # unrecognized backend name
        msg = f"backend '{backend}' is not a recognized langchain backend"
        hint = None
    elif _check_package_installed(pkg):
        return  # installed → emit nothing new
    else:  # known backend, module missing
        display = pkg.replace("_", "-")
        msg = f"backend '{backend}' configured but {display} not installed"
        hint = (
            f'pip install "{BACKEND_EXTRAS[backend]}"'
            " (needed for --llm-method langchain)"
        )
    out.add(Row("Langchain backend", symbols["warning"], msg))
    if hint:
        out.add(hint_row(f"-> {hint}"))
