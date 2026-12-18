"""Registered fact sources (``SOURCES``); types live in ``base``."""

from __future__ import annotations

from .base import FactSource
from .build_refresh import BuildRefreshSource
from .cpu import CpuSource
from .issue_cache import IssueCacheSource
from .jenkins import JenkinsSource
from .pr_health import PrHealthSource
from .rate_limit import RateLimitSource
from .repo_alerts import RepoAlertsSource
from .sessions import SessionsSource

SOURCES: list[FactSource] = [
    IssueCacheSource(),
    SessionsSource(),
    RateLimitSource(),
    PrHealthSource(),
    JenkinsSource(),
    BuildRefreshSource(),
    CpuSource(),
    RepoAlertsSource(),
]
