"""Tests for step_params, the per-step step_N_all_params.json builder."""

import json
from typing import Any
from unittest.mock import patch

from mcp_coder.config import MLflowConfig
from mcp_coder.llm.mlflow_logger import MLflowLogger, step_params


class TestStepParams:
    """step_params returns a fixed set of per-step fields."""

    def test_all_keys_in_order(self) -> None:
        """Every documented key is present, in the documented order."""
        metadata = {
            "model": "m",
            "working_directory": "/w",
            "branch_name": "b",
            "workflow": "implement",
            "step_name": "step_1",
            "stream_file": "/w/logs/x.ndjson",
            "stream_file_url": "https://ci/x",
            "started_at": "2026-12-13T09:00:00+00:00",
            "ended_at": "2026-12-13T09:05:00+00:00",
            "status": "finished",
        }

        result = step_params("hello", metadata, "claude")

        assert list(result) == [
            "model",
            "provider",
            "working_directory",
            "branch_name",
            "workflow",
            "step_name",
            "stream_file",
            "stream_file_url",
            "prompt_length",
            "started_at",
            "ended_at",
            "status",
        ]
        assert result == {
            "model": "m",
            "provider": "claude",
            "working_directory": "/w",
            "branch_name": "b",
            "workflow": "implement",
            "step_name": "step_1",
            "stream_file": "/w/logs/x.ndjson",
            "stream_file_url": "https://ci/x",
            "prompt_length": 5,
            "started_at": "2026-12-13T09:00:00+00:00",
            "ended_at": "2026-12-13T09:05:00+00:00",
            "status": "finished",
        }

    def test_missing_metadata_defaults(self) -> None:
        """Missing model becomes 'unknown'; other missing fields become None."""
        result = step_params("", {}, "langchain")

        assert result["model"] == "unknown"
        assert result["provider"] == "langchain"
        assert result["prompt_length"] == 0
        for key in (
            "working_directory",
            "branch_name",
            "workflow",
            "step_name",
            "stream_file",
            "stream_file_url",
            "started_at",
            "ended_at",
            "status",
        ):
            assert result[key] is None


class TestLogStepParamsAndArtifactsUsesBuilder:
    """Phase 2 writes step_N_all_params.json with the same builder."""

    def test_all_params_artifact_equals_step_params(self) -> None:
        """The phase-2 params artifact equals step_params and keeps workflow."""
        mlflow_logger = MLflowLogger(MLflowConfig(enabled=False))
        metadata: dict[str, Any] = {
            "working_directory": "/w",
            "workflow": "implement",
            "step_name": "finalisation",
        }
        response_data: dict[str, Any] = {"text": "ok", "provider": "claude"}

        with (
            patch.object(mlflow_logger, "log_artifact") as mock_artifact,
            patch.object(mlflow_logger, "log_params"),
        ):
            mlflow_logger._log_step_params_and_artifacts(  # noqa: SLF001
                3, "prompt", response_data, metadata
            )

        params_calls = [
            c
            for c in mock_artifact.call_args_list
            if c[0][1] == "step_3_all_params.json"
        ]
        assert len(params_calls) == 1
        logged = json.loads(params_calls[0][0][0])
        assert logged == step_params("prompt", metadata, "claude")
        assert logged["workflow"] == "implement"
