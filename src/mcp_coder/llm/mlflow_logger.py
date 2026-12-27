"""MLflow logging for LLM conversations with graceful fallback.

This module provides optional MLflow logging that gracefully handles
cases where MLflow is not installed or configured.
"""

import json
import logging
import os
import tempfile
from collections import OrderedDict
from datetime import datetime
from typing import Any

from ..config import MLflowConfig
from ..utils import load_mlflow_config
from .mlflow_metrics import (
    ConversationMetrics,
    read_cost,
    read_duration_ms,
    read_usage,
)

logger = logging.getLogger(__name__)

__all__ = [
    "MLflowLogger",
    "is_mlflow_available",
    "step_params",
]

# Global flag to track MLflow availability (cached after first check)
_mlflow_available: bool | None = None


def step_params(prompt: str, metadata: dict[str, Any], provider: str) -> dict[str, Any]:
    """Per-step fields written to step_N_all_params.json (phase 1 and phase 2).

    Both phases use this one builder, so a rewrite in phase 2 cannot drop a
    field that phase 1 wrote.

    Args:
        prompt: The user prompt.
        metadata: Conversation metadata (model, working_directory, branch_name,
            workflow, step_name, stream_file, stream_file_url, started_at,
            ended_at, status); a missing model becomes "unknown", other
            missing keys None.
        provider: LLM provider name.

    Returns:
        Dict of the per-step fields, in a fixed key order.
    """
    return {
        "model": metadata.get("model", "unknown"),
        "provider": provider,
        "working_directory": metadata.get("working_directory"),
        "branch_name": metadata.get("branch_name"),
        "workflow": metadata.get("workflow"),
        "step_name": metadata.get("step_name"),
        "stream_file": metadata.get("stream_file"),
        "stream_file_url": metadata.get("stream_file_url"),
        "prompt_length": len(prompt),
        "started_at": metadata.get("started_at"),
        "ended_at": metadata.get("ended_at"),
        "status": metadata.get("status"),
    }


def is_mlflow_available() -> bool:
    """Check if MLflow is available for import.

    Returns:
        True if MLflow can be imported, False otherwise

    Note:
        Result is cached after first call for performance.
    """
    global _mlflow_available  # noqa: PLW0603  # module-level state, reset by tests

    if _mlflow_available is None:
        try:
            import mlflow  # pylint: disable=import-error

            del mlflow

            _mlflow_available = True
            logger.debug("MLflow is available")
        except ImportError:
            _mlflow_available = False
            logger.debug("MLflow is not installed")

    return _mlflow_available


class MLflowLogger:
    """MLflow logger with graceful fallback when MLflow is unavailable.

    This logger handles all MLflow operations with comprehensive error handling,
    ensuring that the main application continues to work even if MLflow fails.
    """

    _MAX_SESSION_MAP_SIZE: int = 100

    def __init__(self, config: MLflowConfig | None = None) -> None:
        """Initialize MLflow logger.

        Args:
            config: MLflow configuration. If None, loads from config.toml
        """
        self.config = config or load_mlflow_config()
        self.active_run_id: str | None = None
        self._mlflow_module: Any = None
        self._session_run_map: OrderedDict[str, str] = OrderedDict()
        self._run_step_count: dict[str, int] = {}

        # Only initialize MLflow if it's available and enabled
        if self.config.enabled and is_mlflow_available():
            try:
                self._initialize_mlflow()
            except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
                logger.warning(f"Failed to initialize MLflow: {e}")
                self.config.enabled = False  # Disable to prevent further attempts

    def _initialize_mlflow(self) -> None:
        """Initialize MLflow tracking and experiment."""
        try:
            import mlflow  # pylint: disable=import-error

            self._mlflow_module = mlflow

            # Set tracking URI if specified
            if self.config.tracking_uri:
                uri = self.config.tracking_uri
                # Check if URI already has a scheme (file://, http://, sqlite://, etc.)
                if "://" in uri:
                    # For SQLite URIs, expand ~ in the path portion
                    if uri.startswith("sqlite:///"):
                        path_part = uri[len("sqlite:///") :]
                        if "~" in path_part:
                            expanded_path = os.path.expanduser(path_part)
                            # Convert Windows backslashes to forward slashes
                            expanded_path = expanded_path.replace("\\", "/")
                            tracking_uri = f"sqlite:///{expanded_path}"
                        else:
                            tracking_uri = uri
                    else:
                        # Other URIs (http://, file://) use as-is
                        tracking_uri = uri
                else:
                    # Plain path - expand ~ and convert to file URI
                    expanded_path = os.path.expanduser(uri)
                    abs_path = os.path.abspath(expanded_path)
                    # Convert to file URI format
                    if os.name == "nt":  # Windows
                        tracking_uri = "file:///" + abs_path.replace("\\", "/")
                    else:
                        tracking_uri = "file://" + abs_path
                mlflow.set_tracking_uri(tracking_uri)
                logger.debug(
                    f"MLflow tracking URI set to: {tracking_uri} (from {self.config.tracking_uri})"
                )

            # Set or create experiment with optional artifact location
            try:
                # If artifact_location is specified, create/get experiment with that location
                if self.config.artifact_location:
                    # Expand ~ and convert to absolute path
                    artifact_root = os.path.expanduser(self.config.artifact_location)
                    artifact_root = os.path.abspath(artifact_root)

                    # Convert to file:// URI format for MLflow
                    if os.name == "nt":  # Windows
                        artifact_uri = "file:///" + artifact_root.replace("\\", "/")
                    else:
                        artifact_uri = "file://" + artifact_root

                    # Get or create experiment with specified artifact location
                    experiment = mlflow.get_experiment_by_name(
                        self.config.experiment_name
                    )
                    if experiment is None:
                        # Create new experiment with artifact location
                        mlflow.create_experiment(
                            self.config.experiment_name, artifact_location=artifact_uri
                        )
                        logger.debug(
                            f"Created MLflow experiment '{self.config.experiment_name}' "
                            f"with artifact_location: {artifact_uri}"
                        )
                    else:
                        logger.debug(
                            f"Using existing MLflow experiment '{self.config.experiment_name}' "
                            f"(artifact_location: {experiment.artifact_location})"
                        )
                    mlflow.set_experiment(self.config.experiment_name)
                else:
                    # Use default artifact location
                    mlflow.set_experiment(self.config.experiment_name)
                    logger.debug(
                        f"MLflow experiment set to: {self.config.experiment_name}"
                    )
            except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
                logger.warning(
                    f"Failed to set MLflow experiment '{self.config.experiment_name}': {e}"
                )

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.error(f"Failed to initialize MLflow: {e}")
            raise

    def has_session(self, session_id: str) -> bool:
        """Check if a session_id is in the session map.

        Args:
            session_id: The Claude session ID to look up

        Returns:
            True if the session is known, False otherwise
        """
        return session_id in self._session_run_map

    def current_step(self) -> int:
        """Return the current step index for the active run (0 if no run or first step)."""
        if not self.active_run_id:
            return 0
        return self._run_step_count.get(self.active_run_id, 0)

    def _advance_step(self) -> None:
        """Increment the step counter for the active run."""
        if self.active_run_id:
            self._run_step_count[self.active_run_id] = self.current_step() + 1

    def start_run(
        self,
        session_id: str | None = None,
        run_name: str | None = None,
        tags: dict[str, str] | None = None,
    ) -> str | None:
        """Start an MLflow run for conversation tracking.

        Args:
            session_id: Optional Claude session ID; if known, resumes the existing run
            run_name: Optional name for the run (used only when creating a new run)
            tags: Optional tags to add to the run (used only when creating a new run)

        Returns:
            Run ID if successful, None if MLflow unavailable or disabled
        """
        if not self._is_enabled():
            return None

        try:
            import mlflow  # pylint: disable=import-error

            # Resume existing run when session is known
            if session_id is not None and session_id in self._session_run_map:
                if self.active_run_id is not None:
                    logger.warning(
                        f"start_run called with active run {self.active_run_id}; "
                        "ending it before resuming session run"
                    )
                    mlflow.end_run()
                    self.active_run_id = None
                run = mlflow.start_run(run_id=self._session_run_map[session_id])
                resumed_id: str = run.info.run_id
                self.active_run_id = resumed_id
                logger.debug(f"Resumed MLflow run: {resumed_id}")
                return resumed_id

            # Generate run name if not provided
            if not run_name:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                run_name = f"conversation_{timestamp}"

            # Start the run
            run = mlflow.start_run(run_name=run_name)
            run_id: str = run.info.run_id
            self.active_run_id = run_id

            # Add default tags
            default_tags = {
                "mlflow.source.name": "mcp-coder",
                "conversation.timestamp": datetime.now().isoformat(),
            }
            if tags:
                default_tags.update(tags)

            mlflow.set_tags(default_tags)
            logger.debug(f"Started MLflow run: {run_id}")
            return run_id

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to start MLflow run: {e}")
            return None

    def log_params(self, params: dict[str, Any]) -> None:
        """Log parameters to the current MLflow run.

        Args:
            params: Parameters to log
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        try:
            import mlflow  # pylint: disable=import-error

            # Convert all values to strings for MLflow compatibility
            str_params = {k: str(v) for k, v in params.items() if v is not None}
            mlflow.log_params(str_params)
            logger.debug(f"Logged {len(str_params)} parameters to MLflow")

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to log parameters to MLflow: {e}")

    def log_metrics(self, metrics: dict[str, float], step: int | None = None) -> None:
        """Log metrics to the current MLflow run.

        Args:
            metrics: Metrics to log (must be numeric)
            step: Optional step index for time-series metrics
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        try:
            import mlflow  # pylint: disable=import-error

            # Filter to only numeric values
            numeric_metrics = {}
            for k, v in metrics.items():
                try:
                    numeric_metrics[k] = float(v)
                except (TypeError, ValueError):
                    logger.debug(f"Skipping non-numeric metric '{k}': {v}")

            if numeric_metrics:
                if step is None:
                    mlflow.log_metrics(numeric_metrics)
                else:
                    for key, value in numeric_metrics.items():
                        mlflow.log_metric(key, value, step=step)
                logger.debug(f"Logged {len(numeric_metrics)} metrics to MLflow")

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to log metrics to MLflow: {e}")

    def log_artifact(self, content: str, filename: str) -> None:
        """Log a text artifact to the current MLflow run.

        Args:
            content: Content to log
            filename: Name of the artifact file
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        try:
            import mlflow  # pylint: disable=import-error

            # Create temporary directory and file with the correct name
            temp_dir = tempfile.mkdtemp()
            temp_path = os.path.join(temp_dir, filename)

            try:
                # Write content to file with proper name
                with open(temp_path, "w", encoding="utf-8") as f:
                    f.write(content)

                # Log the file to MLflow
                mlflow.log_artifact(temp_path, "conversation_data")
                logger.debug(f"Logged artifact '{filename}' to MLflow")
            finally:
                # Clean up temporary file and directory
                try:
                    os.unlink(temp_path)
                    os.rmdir(temp_dir)
                except OSError:
                    pass

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to log artifact '{filename}' to MLflow: {e}")

    def _log_step_params_and_artifacts(
        self,
        step: int,
        prompt: str,
        response_data: dict[str, Any],
        metadata: dict[str, Any],
    ) -> None:
        """Log step params and artifacts shared by conversation logging methods.

        Logs stable params at step 0, plus step-prefixed all_params, prompt,
        and conversation artifacts. Does NOT advance the step counter.

        Args:
            step: Current step index
            prompt: The user prompt
            response_data: LLM response data
            metadata: Additional metadata
        """
        # Stable params only at step 0
        if step == 0:
            stable_params = {
                "model": metadata.get("model", "unknown"),
                "provider": response_data.get("provider", "unknown"),
                "working_directory": metadata.get("working_directory"),
            }
            self.log_params(stable_params)

        # All param values as step artifact
        all_params = step_params(
            prompt, metadata, response_data.get("provider", "unknown")
        )
        self.log_artifact(
            json.dumps(all_params, indent=2, default=str),
            f"step_{step}_all_params.json",
        )

        # Step-prefixed artifacts
        self.log_artifact(prompt, f"step_{step}_prompt.txt")
        conversation_data = {
            "prompt": prompt,
            "response_data": response_data,
            "metadata": metadata,
        }
        self.log_artifact(
            json.dumps(conversation_data, indent=2, default=str),
            f"step_{step}_conversation.json",
        )

    def log_conversation(
        self,
        prompt: str,
        response_data: dict[str, Any],
        metadata: dict[str, Any],
    ) -> None:
        """Log a complete conversation to MLflow with step-aware metrics.

        Args:
            prompt: The user prompt
            response_data: LLM response data
            metadata: Additional metadata
        """
        if not self._is_enabled():
            return

        try:
            step = self.current_step()

            self._log_step_params_and_artifacts(step, prompt, response_data, metadata)

            # Collect all numeric metrics
            numeric_metrics: dict[str, float] = {
                "prompt_length": float(len(prompt)),
            }
            duration_ms = read_duration_ms(response_data)
            if duration_ms is not None:
                numeric_metrics["duration_ms"] = duration_ms
            cost = read_cost(response_data)
            if cost is not None:
                numeric_metrics["cost_usd"] = cost

            # Usage metrics
            for key, value in read_usage(response_data).items():
                numeric_metrics[f"usage_{key}"] = value

            # Performance metrics
            try:
                metrics_calculator = ConversationMetrics()
                perf_metrics = metrics_calculator.extract_performance_metrics(
                    response_data
                )
                numeric_metrics.update(perf_metrics)
            except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
                logger.debug(f"Failed to calculate performance metrics: {e}")

            self.log_metrics(numeric_metrics, step=step)
            self._advance_step()

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to log conversation to MLflow: {e}")

    def log_error_metrics(
        self, error: Exception, duration_ms: int | None = None
    ) -> None:
        """Log error-specific metrics to MLflow.

        Args:
            error: The exception that occurred
            duration_ms: Duration before error occurred
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        try:
            # Basic error metrics
            error_metrics = {"has_error": 1.0}
            if duration_ms is not None:
                error_metrics["error_duration_ms"] = float(duration_ms)

            # Advanced error metrics if available
            try:
                metrics_calculator = ConversationMetrics()
                advanced_error_metrics = metrics_calculator.get_error_metrics(
                    error, duration_ms
                )
                error_metrics.update(advanced_error_metrics)
            except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
                logger.debug(f"Failed to calculate advanced error metrics: {e}")

            self.log_metrics(error_metrics, step=self.current_step())
            self._advance_step()

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to log error metrics to MLflow: {e}")

    def log_conversation_artifacts(
        self,
        prompt: str,
        response_data: dict[str, Any],
        metadata: dict[str, Any],
    ) -> None:
        """Log prompt params and artifacts for a conversation (no metrics).

        Args:
            prompt: The user prompt
            response_data: LLM response data
            metadata: Additional metadata
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        step = self.current_step()
        self._log_step_params_and_artifacts(step, prompt, response_data, metadata)
        self._advance_step()

    def end_run(self, status: str = "FINISHED", session_id: str | None = None) -> None:
        """End the current MLflow run.

        Args:
            status: Run status (FINISHED, FAILED, KILLED)
            session_id: Optional Claude session ID; if provided, stores session→run mapping
        """
        if not self._is_enabled() or not self.active_run_id:
            return

        try:
            import mlflow  # pylint: disable=import-error

            # Clean up step count when run won't be resumed
            if session_id is None and self.active_run_id in self._run_step_count:
                del self._run_step_count[self.active_run_id]

            # Store session→run mapping with LRU eviction before clearing run_id
            if session_id is not None:
                self._session_run_map.pop(session_id, None)  # reset LRU order
                self._session_run_map[session_id] = self.active_run_id
                if len(self._session_run_map) > self._MAX_SESSION_MAP_SIZE:
                    _, evicted_run_id = self._session_run_map.popitem(last=False)
                    self._run_step_count.pop(evicted_run_id, None)  # evict LRU

            mlflow.end_run(status=status)
            logger.debug(f"Ended MLflow run: {self.active_run_id}")
            self.active_run_id = None

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to end MLflow run: {e}")
            self.active_run_id = None  # Clear anyway to prevent stuck state

    def _is_enabled(self) -> bool:
        """Check if MLflow logging is enabled and available.

        Returns:
            True if MLflow is enabled in config and available for import.
        """
        return self.config.enabled and is_mlflow_available()


# Singleton instance for global use
_global_logger: MLflowLogger | None = None


def get_mlflow_logger() -> MLflowLogger:
    """Get the global MLflow logger instance.

    Returns:
        Global MLflowLogger instance (created on first call)
    """
    global _global_logger  # noqa: PLW0603  # module-level state, reset by tests
    if _global_logger is None:
        config = load_mlflow_config()  # Explicitly load config to satisfy tests
        _global_logger = MLflowLogger(config)
    return _global_logger
