"""Performance metrics for MLflow conversation logging.

This module provides objective performance metrics for LLM conversations,
focusing on measurable, actionable data like duration, cost, and token usage.
"""

import logging
from typing import Any, TypeGuard

logger = logging.getLogger(__name__)

__all__ = [
    "ConversationMetrics",
    "extract_performance_metrics",
    "get_error_metrics",
    "read_cost",
    "read_duration_ms",
    "read_usage",
]


def _is_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def read_usage(response_data: dict[str, Any]) -> dict[str, float]:
    """Read numeric token counts from ``raw_response["usage"]``.

    Args:
        response_data: LLM response data.

    Returns:
        Each numeric, non-bool usage value as a float, keyed by its usage key;
        an empty dict when ``raw_response`` or its ``usage`` is absent or empty.
    """
    raw_response = response_data.get("raw_response")
    if not isinstance(raw_response, dict):
        return {}
    usage = raw_response.get("usage")
    if not isinstance(usage, dict):
        return {}
    return {str(key): float(value) for key, value in usage.items() if _is_number(value)}


def read_cost(response_data: dict[str, Any]) -> float | None:
    """Read the cost from ``raw_response["cost_usd"]``.

    Args:
        response_data: LLM response data.

    Returns:
        The cost as a float when it is an int or float and not a bool,
        otherwise None.
    """
    raw_response = response_data.get("raw_response")
    if not isinstance(raw_response, dict):
        return None
    cost = raw_response.get("cost_usd")
    if not _is_number(cost):
        return None
    return float(cost)


def read_duration_ms(response_data: dict[str, Any]) -> float | None:
    """Read the duration from ``raw_response["duration_ms"]``.

    Args:
        response_data: LLM response data.

    Returns:
        The duration in milliseconds as a float when it is an int or float
        and not a bool, otherwise None.
    """
    raw_response = response_data.get("raw_response")
    if not isinstance(raw_response, dict):
        return None
    duration = raw_response.get("duration_ms")
    if not _is_number(duration):
        return None
    return float(duration)


class ConversationMetrics:
    """Calculates objective performance metrics for conversation analysis."""

    def extract_performance_metrics(
        self, response_data: dict[str, Any]
    ) -> dict[str, float]:
        """Extract performance-related metrics from response data.

        Token usage comes from ``raw_response["usage"]`` and cost from
        ``raw_response["cost_usd"]``. A metric is present only when all its
        inputs are present and each denominator is > 0; missing inputs never
        produce zeros.

        Args:
            response_data: LLM response data

        Returns:
            Dictionary of performance metrics, each key only when computable:
            - cost_usd
            - input_tokens, output_tokens, cache_tokens (cache_read_input_tokens)
            - total_tokens = input_tokens + output_tokens
            - output_input_ratio = output_tokens / input_tokens
            - tokens_per_dollar, cost_per_thousand_tokens (based on total_tokens)
            - cache_hit_ratio = cache_read / (input + cache_read + cache_creation,
              the last only when present)

            Claude's ``input_tokens`` excludes cache tokens, so total_tokens and
            the ratios count only non-cached input.
        """
        metrics: dict[str, float] = {}

        try:
            usage = read_usage(response_data)
            cost = read_cost(response_data)
            if cost is not None:
                metrics["cost_usd"] = cost

            input_tokens = usage.get("input_tokens")
            output_tokens = usage.get("output_tokens")
            cache_read = usage.get("cache_read_input_tokens")
            if input_tokens is not None:
                metrics["input_tokens"] = input_tokens
            if output_tokens is not None:
                metrics["output_tokens"] = output_tokens
            if cache_read is not None:
                metrics["cache_tokens"] = cache_read

            if input_tokens is not None and output_tokens is not None:
                total_tokens = input_tokens + output_tokens
                metrics["total_tokens"] = total_tokens
                if input_tokens > 0:
                    metrics["output_input_ratio"] = output_tokens / input_tokens
                if cost is not None and cost > 0 and total_tokens > 0:
                    metrics["tokens_per_dollar"] = total_tokens / cost
                    metrics["cost_per_thousand_tokens"] = (cost / total_tokens) * 1000

            if input_tokens is not None and cache_read is not None:
                denominator = (
                    input_tokens
                    + cache_read
                    + usage.get("cache_creation_input_tokens", 0.0)
                )
                if denominator > 0:
                    metrics["cache_hit_ratio"] = cache_read / denominator

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to extract performance metrics: {e}")

        return metrics

    def get_error_metrics(
        self, error: Exception | None, duration_ms: int | None
    ) -> dict[str, float]:
        """Extract error-related metrics.

        Args:
            error: Exception that occurred (if any)
            duration_ms: Duration before error occurred

        Returns:
            Dictionary of error metrics including:
            - has_error (0.0 or 1.0)
            - error_type_code (numeric classification)
            - error_severity (1.0=low, 2.0=medium, 3.0=high)
            - time_to_error_ms, time_to_error_seconds
            - failure_speed (1.0=fast, 2.0=slow)
        """
        metrics: dict[str, float] = {}

        try:
            if error is not None:
                metrics["has_error"] = 1.0

                # Numeric error type classification
                error_name = type(error).__name__.lower()
                if "timeout" in error_name or "connection" in error_name:
                    metrics["error_type_code"] = 1.0  # Network/timeout errors
                elif "permission" in error_name or "auth" in error_name:
                    metrics["error_type_code"] = 2.0  # Permission errors
                elif "value" in error_name or "type" in error_name:
                    metrics["error_type_code"] = 3.0  # Data/type errors
                else:
                    metrics["error_type_code"] = 0.0  # Unknown/other errors

                # Error severity classification
                if any(
                    word in error_name for word in ["timeout", "connection", "network"]
                ):
                    metrics["error_severity"] = 2.0  # Medium - infrastructure
                elif any(
                    word in error_name for word in ["permission", "auth", "access"]
                ):
                    metrics["error_severity"] = 2.0  # Medium - auth/permission
                elif any(
                    word in error_name for word in ["value", "type", "attribute", "key"]
                ):
                    metrics["error_severity"] = 1.0  # Low - data/code issues
                else:
                    metrics["error_severity"] = 3.0  # High - unknown/critical

                # Time to error
                if duration_ms is not None:
                    metrics["time_to_error_ms"] = float(duration_ms)
                    metrics["time_to_error_seconds"] = float(duration_ms) / 1000

                    # Quick failure vs slow failure
                    if duration_ms < 5000:  # < 5 seconds
                        metrics["failure_speed"] = 1.0  # Fast failure
                    else:
                        metrics["failure_speed"] = 2.0  # Slow failure
            else:
                metrics["has_error"] = 0.0

        except Exception as e:  # pylint: disable=broad-exception-caught  # mlflow graceful-degradation — optional dependency
            logger.warning(f"Failed to extract error metrics: {e}")
            metrics["has_error"] = 0.0

        return metrics


# Convenience functions for direct use
def extract_performance_metrics(response_data: dict[str, Any]) -> dict[str, float]:
    """Extract performance metrics.

    Returns:
        Dictionary of performance metrics.
    """
    metrics = ConversationMetrics()
    return metrics.extract_performance_metrics(response_data)


def get_error_metrics(
    error: Exception | None, duration_ms: int | None
) -> dict[str, float]:
    """Get error metrics.

    Returns:
        Dictionary of error metrics.
    """
    metrics = ConversationMetrics()
    return metrics.get_error_metrics(error, duration_ms)
