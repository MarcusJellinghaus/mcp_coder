"""Tests for usage/cost helpers and performance metrics in mlflow_metrics."""

from typing import Any

import pytest

from mcp_coder.llm.mlflow_metrics import (
    ConversationMetrics,
    read_cost,
    read_duration_ms,
    read_usage,
)

TOKEN_KEYS = {
    "input_tokens",
    "output_tokens",
    "total_tokens",
    "output_input_ratio",
    "cache_tokens",
    "cache_hit_ratio",
    "tokens_per_dollar",
    "cost_per_thousand_tokens",
}


def _metrics(raw_response: Any) -> dict[str, float]:
    return ConversationMetrics().extract_performance_metrics(
        {"raw_response": raw_response}
    )


class TestReadUsage:
    """read_usage reads only numeric keys of raw_response["usage"]."""

    def test_all_keys_present(self) -> None:
        usage = {
            "input_tokens": 10,
            "output_tokens": 20,
            "cache_read_input_tokens": 30,
            "cache_creation_input_tokens": 40,
        }
        result = read_usage({"raw_response": {"usage": usage}})
        assert result == {
            "input_tokens": 10.0,
            "output_tokens": 20.0,
            "cache_read_input_tokens": 30.0,
            "cache_creation_input_tokens": 40.0,
        }
        assert all(isinstance(v, float) for v in result.values())

    def test_partial(self) -> None:
        result = read_usage({"raw_response": {"usage": {"output_tokens": 5}}})
        assert result == {"output_tokens": 5.0}

    def test_empty_usage(self) -> None:
        assert read_usage({"raw_response": {"usage": {}}}) == {}

    @pytest.mark.parametrize(
        "response_data",
        [
            {"raw_response": {}},
            {},
            {"raw_response": "not a dict"},
            {"raw_response": None},
            {"raw_response": {"usage": "not a dict"}},
        ],
    )
    def test_absent(self, response_data: dict[str, Any]) -> None:
        assert read_usage(response_data) == {}

    def test_bool_and_string_values_dropped(self) -> None:
        usage = {"input_tokens": True, "output_tokens": "12", "cache_tokens": 3}
        result = read_usage({"raw_response": {"usage": usage}})
        assert result == {"cache_tokens": 3.0}


class TestReadCost:
    """read_cost reads only raw_response["cost_usd"] when numeric."""

    def test_number(self) -> None:
        assert read_cost({"raw_response": {"cost_usd": 0.25}}) == 0.25

    def test_int_is_float(self) -> None:
        cost = read_cost({"raw_response": {"cost_usd": 1}})
        assert cost == 1.0
        assert isinstance(cost, float)

    def test_none(self) -> None:
        assert read_cost({"raw_response": {"cost_usd": None}}) is None

    def test_bool(self) -> None:
        assert read_cost({"raw_response": {"cost_usd": True}}) is None

    @pytest.mark.parametrize(
        "response_data",
        [{"raw_response": {}}, {}, {"raw_response": "not a dict"}],
    )
    def test_absent(self, response_data: dict[str, Any]) -> None:
        assert read_cost(response_data) is None

    def test_top_level_cost_ignored(self) -> None:
        assert read_cost({"cost_usd": 0.5, "raw_response": {}}) is None


class TestReadDurationMs:
    """read_duration_ms reads only raw_response["duration_ms"] when numeric."""

    def test_int_is_float(self) -> None:
        duration = read_duration_ms({"raw_response": {"duration_ms": 1500}})
        assert duration == 1500.0
        assert isinstance(duration, float)

    def test_float(self) -> None:
        assert read_duration_ms({"raw_response": {"duration_ms": 12.5}}) == 12.5

    def test_bool(self) -> None:
        assert read_duration_ms({"raw_response": {"duration_ms": True}}) is None

    def test_string(self) -> None:
        assert read_duration_ms({"raw_response": {"duration_ms": "1500"}}) is None

    @pytest.mark.parametrize(
        "response_data",
        [
            {"raw_response": {}},
            {},
            {"raw_response": "not a dict"},
            {"raw_response": None},
        ],
    )
    def test_absent(self, response_data: dict[str, Any]) -> None:
        assert read_duration_ms(response_data) is None

    def test_top_level_duration_ignored(self) -> None:
        assert read_duration_ms({"duration_ms": 1500, "raw_response": {}}) is None


class TestExtractPerformanceMetrics:
    """Token and cost metrics are logged only when their inputs are present."""

    def test_full_usage_and_cost(self) -> None:
        metrics = _metrics(
            {
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 300,
                    "cache_read_input_tokens": 50,
                    "cache_creation_input_tokens": 50,
                },
                "cost_usd": 0.02,
            }
        )
        assert metrics["input_tokens"] == 100.0
        assert metrics["output_tokens"] == 300.0
        assert metrics["total_tokens"] == 400.0
        assert metrics["output_input_ratio"] == pytest.approx(3.0)
        assert metrics["cache_tokens"] == 50.0
        assert metrics["cache_hit_ratio"] == pytest.approx(50 / 200)
        assert metrics["cost_usd"] == 0.02
        assert metrics["tokens_per_dollar"] == pytest.approx(400 / 0.02)
        assert metrics["cost_per_thousand_tokens"] == pytest.approx(0.02 / 400 * 1000)

    def test_only_output_tokens(self) -> None:
        metrics = _metrics({"usage": {"output_tokens": 7}})
        assert set(metrics) & TOKEN_KEYS == {"output_tokens"}
        assert metrics["output_tokens"] == 7.0

    @pytest.mark.parametrize("raw_response", [{"usage": {}}, {}, None])
    def test_empty_or_absent_usage(self, raw_response: Any) -> None:
        metrics = _metrics(raw_response)
        assert not set(metrics) & TOKEN_KEYS

    def test_zero_input_no_output_input_ratio(self) -> None:
        metrics = _metrics({"usage": {"input_tokens": 0, "output_tokens": 5}})
        assert metrics["total_tokens"] == 5.0
        assert "output_input_ratio" not in metrics

    def test_zero_cache_read_is_logged(self) -> None:
        metrics = _metrics(
            {"usage": {"input_tokens": 10, "cache_read_input_tokens": 0}}
        )
        assert metrics["cache_tokens"] == 0.0
        assert metrics["cache_hit_ratio"] == 0.0

    def test_cache_hit_ratio_without_creation(self) -> None:
        metrics = _metrics(
            {"usage": {"input_tokens": 30, "cache_read_input_tokens": 10}}
        )
        assert metrics["cache_hit_ratio"] == pytest.approx(10 / 40)

    def test_cache_hit_ratio_with_creation(self) -> None:
        metrics = _metrics(
            {
                "usage": {
                    "input_tokens": 30,
                    "cache_read_input_tokens": 10,
                    "cache_creation_input_tokens": 60,
                }
            }
        )
        assert metrics["cache_hit_ratio"] == pytest.approx(10 / 100)

    def test_zero_denominator_no_cache_hit_ratio(self) -> None:
        metrics = _metrics({"usage": {"input_tokens": 0, "cache_read_input_tokens": 0}})
        assert "cache_hit_ratio" not in metrics

    def test_zero_cost_no_tokens_per_dollar(self) -> None:
        metrics = _metrics(
            {"usage": {"input_tokens": 10, "output_tokens": 10}, "cost_usd": 0.0}
        )
        assert metrics["cost_usd"] == 0.0
        assert "tokens_per_dollar" not in metrics
        assert "cost_per_thousand_tokens" not in metrics

    def test_no_duration_metrics(self) -> None:
        metrics = ConversationMetrics().extract_performance_metrics(
            {"duration_ms": 1500, "raw_response": {"duration_ms": 1500}}
        )
        assert "duration_seconds" not in metrics
        assert "duration_minutes" not in metrics
        assert "duration_ms" not in metrics

    def test_session_info_shape_ignored(self) -> None:
        metrics = _metrics(
            {"session_info": {"usage": {"input_tokens": 10, "output_tokens": 50}}}
        )
        assert not set(metrics) & TOKEN_KEYS
