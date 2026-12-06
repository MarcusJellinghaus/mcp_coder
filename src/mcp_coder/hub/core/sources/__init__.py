"""Registered fact sources (``SOURCES``); types live in ``base``."""

from __future__ import annotations

from .base import FactSource
from .issue_cache import IssueCacheSource
from .rate_limit import RateLimitSource
from .sessions import SessionsSource

SOURCES: list[FactSource] = [IssueCacheSource(), SessionsSource(), RateLimitSource()]
