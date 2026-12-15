"""CONFIG section of the verify command, with the retired env-var warning."""

import os

from ....utils.verify_render import STATUS_SYMBOLS, Row, SectionBuilder
from .formatting import _looks_like_key
from .probes import VerifyProbes

# Retired MCP_CODER_* environment variables mapped to their replacement.
# Unknown-key detection scans config *sections*, so a still-exported retired
# variable produces no signal anywhere else. Add a row here whenever a
# variable stops being read.
_RETIRED_ENV_VARS: dict[str, str] = {
    "MCP_CODER_LLM_LANGCHAIN_ENDPOINT": "MCP_CODER_LLM_LANGCHAIN_BASE_URL",
}


def _print_retired_env_var_warning(
    symbols: dict[str, str], out: SectionBuilder
) -> None:
    """Warn (exit-neutral) when a retired MCP_CODER_* env var is still exported.

    Called unconditionally — outside both provider gates — because a retired
    variable is equally ignored whatever the active provider is. Builds no
    result dict, so it can never affect the exit code.

    Args:
        symbols: Status-symbol map (e.g. ``STATUS_SYMBOLS``) supplying the
            ``"warning"`` marker for the emitted rows.
        out: Builder the rows are added to; the section widens to fit them.
    """
    for old, new in _RETIRED_ENV_VARS.items():
        if not os.environ.get(old):
            continue
        out.add(
            Row(
                old,
                symbols["warning"],
                f"retired env var is set and ignored — use {new}",
            )
        )


def print_config_section(probes: VerifyProbes, out: SectionBuilder) -> None:
    """Print the CONFIG section, grouping ``[table]`` entries TOML-style.

    Args:
        probes: Supplies ``verify_config``.
        out: Builder the section is written through.
    """
    symbols = STATUS_SYMBOLS
    config_result = probes.verify_config()
    out.open("CONFIG")
    status_symbol_map = {
        "ok": symbols["success"],
        "warning": symbols["warning"],
        "error": symbols["failure"],
    }
    last_label: str | None = None
    for entry in config_result["entries"]:
        label = entry["label"]
        symbol = status_symbol_map.get(entry["status"], "")
        value = entry["value"]
        if not label.startswith("["):
            # Top-level rows (Config file, Expected path, Hint, Parse error)
            out.add(Row(label, symbol, value))
            continue
        if label != last_label:
            if last_label is not None:
                out.add("")  # blank line between groups
            out.add(f"  {label}")
            last_label = label
        first, _sep, rest = value.partition(" ")
        if _looks_like_key(first) and rest:
            out.add(Row(first, symbol, rest, 4))
        elif symbol.strip():
            out.add(Row("", symbol, value, 4))
        else:
            out.add(Row("", "", value, 4))

    # Retired env vars — unconditional (outside both provider gates), since a
    # retired variable is ignored whatever the active provider is.
    _print_retired_env_var_warning(symbols, out)
    out.close()
