"""MLFLOW section of the verify command."""

import datetime

from ....utils.verify_render import STATUS_SYMBOLS, SectionBuilder
from .formatting import _format_section
from .probes import VerifyProbes

# Exit-neutral MLflow failures: MLflow is optional, so not installed / disabled
# render as warnings.
_MLFLOW_WARN_KEYS: frozenset[str] = frozenset({"installed", "enabled"})


def print_mlflow_section(
    since: datetime.datetime, probes: VerifyProbes, out: SectionBuilder
) -> None:
    """Print the MLFLOW section.

    Args:
        since: Time before the test prompt; MLflow confirms runs logged after it.
        probes: Supplies ``verify_mlflow``.
        out: Builder the section is written through.
    """
    mlflow_result = probes.verify_mlflow(since=since)
    out.section(
        "MLFLOW",
        _format_section(mlflow_result, STATUS_SYMBOLS, warn_keys=_MLFLOW_WARN_KEYS),
    )
