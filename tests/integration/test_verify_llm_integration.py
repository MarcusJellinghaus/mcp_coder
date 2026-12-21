"""End-to-end integration test: verify with real LLM and MLflow."""

import dataclasses
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.config.mlflow_config import MLflowConfig
from mcp_coder.llm.mlflow_db_utils import query_sqlite_tracking
from tests.cli.commands.verify.conftest import run_verify
from tests.external_config_checks import missing_llm_config


@pytest.mark.llm_integration
def test_llm_configured() -> None:
    """Fails, naming what is missing, when the llm group is not configured."""
    missing = missing_llm_config()
    assert not missing, "llm not configured: " + "; ".join(missing)


@pytest.mark.llm_integration
class TestVerifyEndToEndWithRealLLM:
    """End-to-end test: verify -> real LLM -> real MLflow -> real DB check."""

    def test_execute_verify_logs_to_mlflow(self, tmp_path: Path) -> None:
        """Verify that verify logs the test prompt to MLflow SQLite DB."""
        mlflow = pytest.importorskip("mlflow")

        from mcp_coder.cli.commands.verify.probes import real_probes

        db_path = tmp_path / "verify_test.db"
        sqlite_uri = f"sqlite:///{db_path}"

        mlflow_cfg = MLflowConfig(
            enabled=True,
            tracking_uri=sqlite_uri,
            experiment_name="verify-integration-test",
            artifact_location=str(tmp_path / "artifacts"),
        )

        # Real probes, except: verify reads the real ~/.mcp_coder/config.toml;
        # without these the JENKINS sections would issue live probes against
        # a configured server and could fail the exit-code assertion below.
        probes = dataclasses.replace(
            real_probes(),
            verify_jenkins=MagicMock(return_value=({}, {})),
            verify_config=MagicMock(
                return_value={
                    "entries": [
                        {"label": "Config file", "status": "ok", "value": "ok"}
                    ],
                    "has_error": False,
                }
            ),
        )

        # Patch where the name is used: both modules bind it at import time.
        with (
            patch(
                "mcp_coder.llm.mlflow_logger.load_mlflow_config",
                return_value=mlflow_cfg,
            ),
            patch(
                "mcp_coder.llm.mlflow_verify.load_mlflow_config",
                return_value=mlflow_cfg,
            ),
        ):
            # Reset the global MLflow logger so it picks up the new config
            import mcp_coder.llm.mlflow_logger as _ml

            _ml._global_logger = None

            before_ts = datetime.now(UTC)
            exit_code = run_verify(probes)

        assert exit_code == 0, f"verify returned {exit_code}"

        # DB-level assertion: the test prompt run was logged
        stats = query_sqlite_tracking(
            str(db_path),
            "verify-integration-test",
            since=before_ts,
        )
        assert stats.test_prompt_logged is True, (
            f"Expected test prompt run in DB after {before_ts}, "
            f"got: run_count={stats.run_count}, last={stats.last_run_time}"
        )

        # Cleanup: release file locks before tmp_path cleanup (Windows)
        try:
            mlflow.end_run()
            mlflow.set_tracking_uri("")
        except Exception:  # noqa: BLE001, S110 -- best-effort cleanup
            pass
        import mcp_coder.llm.mlflow_logger as _ml

        _ml._global_logger = None
