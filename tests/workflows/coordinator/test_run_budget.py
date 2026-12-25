"""Tests for the coordinator's GitHub budget state file and skip decision."""

import json
import logging
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError, RateLimitStatus
from mcp_coder.workflows.coordinator.run_budget import (
    STATE_FILE_NAME,
    BudgetState,
    budget_state_path,
    load_budget_state,
    save_run_budget,
    skip_until,
)

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
LIMIT = 5000


def _status(
    remaining: int,
    *,
    limit: int = LIMIT,
    reset_at: datetime | None = None,
    observed_at: datetime | None = None,
) -> RateLimitStatus:
    return RateLimitStatus(
        limit=limit,
        remaining=remaining,
        used=max(limit - remaining, 0),
        reset_at=reset_at or NOW + timedelta(minutes=30),
        observed_at=observed_at or NOW,
    )


def _state(
    records: dict[str, RateLimitStatus] | None = None,
    *,
    started_at: datetime = NOW,
    paused_until: datetime | None = None,
) -> BudgetState:
    return BudgetState(
        started_at=started_at, records=records or {}, paused_until=paused_until
    )


def _record_json(status: RateLimitStatus) -> dict[str, Any]:
    return {
        "limit": status.limit,
        "remaining": status.remaining,
        "used": status.used,
        "reset_at": status.reset_at.isoformat(),
        "observed_at": status.observed_at.isoformat(),
    }


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def _valid_json() -> dict[str, Any]:
    return {
        "started_at": NOW.isoformat(),
        "paused_until": None,
        "records": {"core": _record_json(_status(4000))},
    }


class TestBudgetStatePath:
    """Location of the state file."""

    def test_file_name_in_app_data(self) -> None:
        assert budget_state_path().name == STATE_FILE_NAME == "coordinator_budget.json"


class TestSkipUntilTiers:
    """Stretch-factor tiers applied to the one-minute schedule."""

    @pytest.mark.parametrize(
        ("remaining", "elapsed_s", "expected_next_s"),
        [
            (2500, 1, None),
            (2500, 60, None),
            (1000, 60, 120),
            (1000, 90, None),
            (1000, 120, None),
            (250, 180, 240),
            (250, 210, None),
            (250, 240, None),
        ],
    )
    def test_tiers(
        self, remaining: int, elapsed_s: int, expected_next_s: int | None
    ) -> None:
        state = _state({"core": _status(remaining)})
        now = NOW + timedelta(seconds=elapsed_s)

        result = skip_until(state, now)

        if expected_next_s is None:
            assert result is None
        else:
            assert result is not None
            reason, next_run = result
            assert next_run == NOW + timedelta(seconds=expected_next_s)
            assert reason == f"GitHub budget low (core {remaining}/{LIMIT})"

    def test_below_five_percent_skips_until_reset(self) -> None:
        reset = NOW + timedelta(minutes=20)
        state = _state({"core": _status(4000), "graphql": _status(100, reset_at=reset)})

        result = skip_until(state, NOW + timedelta(minutes=10))

        assert result == (f"GitHub budget low (graphql 100/{LIMIT})", reset)

    def test_below_five_percent_runs_after_reset(self) -> None:
        reset = NOW + timedelta(minutes=20)
        state = _state({"core": _status(100, reset_at=reset)})

        assert skip_until(state, reset + timedelta(seconds=1)) is None

    def test_jitter_does_not_cost_an_extra_minute(self) -> None:
        state = _state({"core": _status(1000)})

        assert skip_until(state, NOW + timedelta(seconds=115)) is None


class TestSkipUntilPause:
    """Rate-limit pause and its combination with the budget."""

    def test_active_pause_with_full_budget_skips(self) -> None:
        paused_until = NOW + timedelta(minutes=5)
        state = _state({"core": _status(5000)}, paused_until=paused_until)

        result = skip_until(state, NOW + timedelta(minutes=1))

        assert result == ("GitHub rate limit pause", paused_until)

    def test_expired_pause_runs(self) -> None:
        state = _state({"core": _status(5000)}, paused_until=NOW + timedelta(minutes=5))

        assert skip_until(state, NOW + timedelta(minutes=6)) is None

    def test_latest_time_applies(self) -> None:
        paused_until = NOW + timedelta(minutes=2)
        reset = NOW + timedelta(minutes=20)
        state = _state(
            {"core": _status(100, reset_at=reset)}, paused_until=paused_until
        )

        result = skip_until(state, NOW + timedelta(minutes=1))

        assert result == ("GitHub rate limit pause", reset)

    def test_pause_later_than_budget_time(self) -> None:
        paused_until = NOW + timedelta(minutes=10)
        state = _state({"core": _status(1000)}, paused_until=paused_until)

        result = skip_until(state, NOW + timedelta(seconds=30))

        assert result == ("GitHub rate limit pause", paused_until)

    def test_none_state_runs(self) -> None:
        assert skip_until(None, NOW) is None

    @pytest.mark.parametrize(
        "records",
        [{}, {"core": _status(0, limit=0)}],
        ids=["empty", "limit-zero"],
    )
    def test_no_record_known_runs(self, records: dict[str, RateLimitStatus]) -> None:
        assert skip_until(_state(records), NOW + timedelta(seconds=1)) is None

    @pytest.mark.parametrize(
        "records",
        [{}, {"core": _status(0, limit=0)}],
        ids=["empty", "limit-zero"],
    )
    def test_no_record_known_with_pause_skips(
        self, records: dict[str, RateLimitStatus]
    ) -> None:
        paused_until = NOW + timedelta(minutes=5)
        state = _state(records, paused_until=paused_until)

        result = skip_until(state, NOW + timedelta(seconds=1))

        assert result == ("GitHub rate limit pause", paused_until)


class TestLoadBudgetState:
    """Tolerant reading of the state file."""

    def test_missing_file(self, tmp_path: Path) -> None:
        assert load_budget_state(tmp_path / "missing.json", NOW) is None

    def test_invalid_json(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        path.write_text("not json", encoding="utf-8")

        assert load_budget_state(path, NOW) is None

    def test_truncated_json(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        path.write_text(json.dumps(_valid_json())[:40], encoding="utf-8")

        assert load_budget_state(path, NOW) is None

    @pytest.mark.parametrize(
        "data",
        [
            [],
            "text",
            {"paused_until": None, "records": {}},
            {"started_at": 5, "paused_until": None, "records": {}},
            {"started_at": NOW.isoformat(), "paused_until": None, "records": []},
            {
                "started_at": NOW.isoformat(),
                "paused_until": None,
                "records": {"core": "x"},
            },
            {
                "started_at": NOW.isoformat(),
                "paused_until": 3,
                "records": {},
            },
        ],
        ids=[
            "list",
            "str",
            "no-start",
            "start-int",
            "records-list",
            "record-str",
            "pause-int",
        ],
    )
    def test_wrong_types(self, tmp_path: Path, data: Any) -> None:
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        assert load_budget_state(path, NOW) is None

    @pytest.mark.parametrize(
        ("field", "value"),
        [("limit", "5000"), ("remaining", 4000.0), ("used", None), ("limit", True)],
    )
    def test_wrong_field_types(self, tmp_path: Path, field: str, value: Any) -> None:
        data = _valid_json()
        data["records"]["core"][field] = value
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        state = load_budget_state(path, NOW)

        assert state is None
        assert skip_until(state, NOW) is None

    def test_start_in_future(self, tmp_path: Path) -> None:
        data = _valid_json()
        data["started_at"] = (NOW + timedelta(seconds=1)).isoformat()
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        assert load_budget_state(path, NOW) is None

    def test_reset_too_far_ahead(self, tmp_path: Path) -> None:
        data = _valid_json()
        data["records"]["core"]["reset_at"] = (NOW + timedelta(minutes=66)).isoformat()
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        assert load_budget_state(path, NOW) is None

    def test_pause_too_far_ahead(self, tmp_path: Path) -> None:
        data = _valid_json()
        data["paused_until"] = (NOW + timedelta(minutes=66)).isoformat()
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        assert load_budget_state(path, NOW) is None

    def test_times_read_back_utc_aware(self, tmp_path: Path) -> None:
        plus_two = NOW.astimezone(timezone(timedelta(hours=2)))
        data = {
            "started_at": plus_two.isoformat(),
            "paused_until": (NOW + timedelta(minutes=5))
            .replace(tzinfo=None)
            .isoformat(),
            "records": {"core": _record_json(_status(4000))},
        }
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        state = load_budget_state(path, NOW)

        assert state is not None
        assert state.started_at == NOW
        assert state.started_at.tzinfo == UTC
        assert state.paused_until == NOW + timedelta(minutes=5)
        assert state.paused_until is not None
        assert state.paused_until.tzinfo == UTC
        assert state.records["core"].reset_at.tzinfo == UTC
        assert state.records["core"].observed_at.tzinfo == UTC

    def test_ignores_uncounted_resources(self, tmp_path: Path) -> None:
        data = _valid_json()
        data["records"]["search"] = _record_json(_status(10))
        path = tmp_path / STATE_FILE_NAME
        _write(path, data)

        state = load_budget_state(path, NOW)

        assert state is not None
        assert set(state.records) == {"core"}


class TestSaveRunBudget:
    """Writing the state file after a run."""

    def test_nothing_seen_does_not_create_file(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME

        save_run_budget(path, started_at=NOW, seen={}, rate_limit=None, now=NOW)

        assert not path.exists()

    def test_nothing_seen_leaves_file_unchanged(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        _write(path, _valid_json())
        before = path.read_text(encoding="utf-8")

        save_run_budget(
            path,
            started_at=NOW + timedelta(minutes=1),
            seen={"search": _status(10)},
            rate_limit=None,
            now=NOW + timedelta(minutes=1),
        )

        assert path.read_text(encoding="utf-8") == before

    def test_rate_limit_with_reset(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        reset = NOW + timedelta(minutes=12)

        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError("limited", reset_at=reset),
            now=NOW,
        )

        state = load_budget_state(path, NOW)
        assert state is not None
        assert state.paused_until == reset

    def test_rate_limit_with_naive_reset_taken_as_utc(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        reset = NOW + timedelta(minutes=12)

        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError(
                "limited", reset_at=reset.replace(tzinfo=None)
            ),
            now=NOW,
        )

        state = load_budget_state(path, NOW)
        assert state is not None
        assert state.paused_until == reset

    def test_rate_limit_without_reset(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME

        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError("limited"),
            now=NOW,
        )

        state = load_budget_state(path, NOW)
        assert state is not None
        assert state.paused_until == NOW + timedelta(minutes=5)

    def test_old_pause_kept_without_rate_limit(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        paused_until = NOW + timedelta(minutes=10)
        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError("limited", reset_at=paused_until),
            now=NOW,
        )
        later = NOW + timedelta(minutes=1)

        save_run_budget(
            path,
            started_at=later,
            seen={"core": _status(4000)},
            rate_limit=None,
            now=later,
        )

        state = load_budget_state(path, later)
        assert state is not None
        assert state.paused_until == paused_until
        assert state.started_at == later

    @pytest.mark.parametrize(
        ("old_minutes", "new_minutes", "expected_minutes"),
        [(10, 3, 10), (3, 10, 10)],
        ids=["old-later", "new-later"],
    )
    def test_later_pause_kept(
        self,
        tmp_path: Path,
        old_minutes: int,
        new_minutes: int,
        expected_minutes: int,
    ) -> None:
        path = tmp_path / STATE_FILE_NAME
        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError(
                "limited", reset_at=NOW + timedelta(minutes=old_minutes)
            ),
            now=NOW,
        )
        later = NOW + timedelta(minutes=1)

        save_run_budget(
            path,
            started_at=later,
            seen={},
            rate_limit=GitHubRateLimitError(
                "limited", reset_at=NOW + timedelta(minutes=new_minutes)
            ),
            now=later,
        )

        state = load_budget_state(path, later)
        assert state is not None
        assert state.paused_until == NOW + timedelta(minutes=expected_minutes)

    def test_expired_old_pause_dropped(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        save_run_budget(
            path,
            started_at=NOW,
            seen={},
            rate_limit=GitHubRateLimitError(
                "limited", reset_at=NOW + timedelta(minutes=2)
            ),
            now=NOW,
        )
        later = NOW + timedelta(minutes=3)

        save_run_budget(
            path,
            started_at=later,
            seen={"core": _status(4000)},
            rate_limit=None,
            now=later,
        )

        state = load_budget_state(path, later)
        assert state is not None
        assert state.paused_until is None

    def test_unseen_resource_kept_or_dropped(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        graphql = _status(3000, reset_at=NOW + timedelta(minutes=30))
        core_old = _status(4500, reset_at=NOW + timedelta(minutes=2))
        save_run_budget(
            path,
            started_at=NOW,
            seen={"core": core_old, "graphql": graphql},
            rate_limit=None,
            now=NOW,
        )
        later = NOW + timedelta(minutes=5)
        core_new = _status(
            4000, reset_at=later + timedelta(minutes=30), observed_at=later
        )

        save_run_budget(
            path, started_at=later, seen={"core": core_new}, rate_limit=None, now=later
        )
        state = load_budget_state(path, later)
        assert state is not None
        assert state.records == {"core": core_new, "graphql": graphql}

        latest = NOW + timedelta(minutes=40)
        graphql_new = _status(
            2000, reset_at=latest + timedelta(minutes=30), observed_at=latest
        )
        save_run_budget(
            path,
            started_at=latest,
            seen={"graphql": graphql_new},
            rate_limit=None,
            now=latest,
        )
        state = load_budget_state(path, latest)
        assert state is not None
        assert state.records == {"graphql": graphql_new}

    def test_only_counted_resources_written(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME

        save_run_budget(
            path,
            started_at=NOW,
            seen={"core": _status(4000), "search": _status(10)},
            rate_limit=None,
            now=NOW,
        )

        data = json.loads(path.read_text(encoding="utf-8"))
        assert set(data["records"]) == {"core"}

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        path = tmp_path / "nested" / "dir" / STATE_FILE_NAME

        save_run_budget(
            path, started_at=NOW, seen={"core": _status(4000)}, rate_limit=None, now=NOW
        )

        assert path.is_file()

    def test_unwritable_path_logs_info(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        path = tmp_path / STATE_FILE_NAME
        path.mkdir()

        with caplog.at_level(logging.INFO):
            save_run_budget(
                path,
                started_at=NOW,
                seen={"core": _status(4000)},
                rate_limit=None,
                now=NOW,
            )

        records = [
            r
            for r in caplog.records
            if r.levelno == logging.INFO and str(path) in r.getMessage()
        ]
        assert records


class TestRoundTrip:
    """Save then load gives back the same state."""

    def test_round_trip(self, tmp_path: Path) -> None:
        path = tmp_path / STATE_FILE_NAME
        started_at = NOW - timedelta(seconds=30)
        seen = {
            "core": _status(4000, observed_at=NOW - timedelta(seconds=10)),
            "graphql": _status(1200, reset_at=NOW + timedelta(minutes=45)),
        }
        reset = NOW + timedelta(minutes=7)

        save_run_budget(
            path,
            started_at=started_at,
            seen=seen,
            rate_limit=GitHubRateLimitError("limited", reset_at=reset),
            now=NOW,
        )

        assert load_budget_state(path, NOW) == BudgetState(
            started_at=started_at, records=seen, paused_until=reset
        )
