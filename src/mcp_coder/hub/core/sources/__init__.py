"""Registered fact sources (``SOURCES``); types live in ``base``."""

from __future__ import annotations

from .base import FactSource
from .issue_cache import IssueCacheSource

SOURCES: list[FactSource] = [IssueCacheSource()]
