"""Registered cycles (``CYCLES``); types live in ``base``."""

from __future__ import annotations

from mcp_coder.jenkins_operations.client import create_jenkins_client
from mcp_coder.workflows.coordinator.cycle import run_dispatch_cycle

from .base import Cycle
from .interactive_launch import InteractiveLaunchCycle
from .launch_bot import LaunchBotCycle

CYCLES: list[Cycle] = [
    InteractiveLaunchCycle(),
    LaunchBotCycle(dispatch=run_dispatch_cycle, client_factory=create_jenkins_client),
]
