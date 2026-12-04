"""Shared fixtures for iCoder tests."""

from __future__ import annotations

from collections.abc import Callable, Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mcp_coder.icoder.core.app_core import AppCore
from mcp_coder.icoder.core.event_log import EventLog
from mcp_coder.icoder.env_setup import RuntimeInfo
from mcp_coder.icoder.permissions import PermissionConfig
from mcp_coder.icoder.services.llm_service import FakeLLMService, LLMService
from mcp_coder.icoder.ui.app import ICoderApp
from mcp_coder.llm.types import StreamEvent
from mcp_coder.utils.mcp_verification import MCPServerInfo


@pytest.fixture
def icoder_app(fake_llm: FakeLLMService, event_log: EventLog) -> ICoderApp:
    """Create ICoderApp with fake dependencies."""
    app_core = AppCore(llm_service=fake_llm, event_log=event_log)
    return ICoderApp(app_core)


@pytest.fixture
def make_icoder_app(
    event_log: EventLog,
) -> Callable[..., ICoderApp]:
    """Factory to create ICoderApp with custom FakeLLM responses or a custom LLM service."""

    def _factory(
        *,
        responses: list[list[StreamEvent]] | None = None,
        llm_service: LLMService | None = None,
        format_tools: bool = True,
    ) -> ICoderApp:
        llm = llm_service or FakeLLMService(responses=responses or [])
        return ICoderApp(
            AppCore(llm_service=llm, event_log=event_log),
            format_tools=format_tools,
        )

    return _factory


FAKE_RUNTIME_INFO = RuntimeInfo(
    mcp_coder_version="0.42.0",
    mcp_coder_utils_version="0.42.0",
    python_version="3.12.0",
    claude_code_version="1.2.3",
    tool_env_path="/fake/tool",
    project_venv_path="/fake/proj/.venv",
    project_dir="/fake/proj",
    env_vars={
        "MCP_CODER_VENV_PATH": "/fake/bin",
        "MCP_CODER_VENV_DIR": "/fake/tool",
        "MCP_CODER_PROJECT_DIR": "/fake/proj",
    },
    mcp_servers=[
        MCPServerInfo(
            name="mcp-tools-py",
            path=Path("/fake/mcp-tools-py"),
            version="1.0",
        ),
    ],
)


def make_icoder_args(tmp_path: Path) -> MagicMock:
    """Create a mock args namespace for execute_icoder."""
    args = MagicMock()
    args.project_dir = str(tmp_path)
    args.llm_method = None
    args.mcp_config = None
    args.settings = None
    args.session_id = None
    args.continue_session = False
    args.continue_session_from = None
    args.initial_color = None
    return args


def patch_icoder_deps(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Patch common icoder dependencies for wiring tests."""
    from mcp_coder.icoder.ui.app import ICoderApp

    monkeypatch.setattr(ICoderApp, "__init__", lambda self, app_core, **kw: None)
    monkeypatch.setattr(ICoderApp, "run", lambda self: None)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.setup_icoder_environment",
        lambda *_a, **_kw: FAKE_RUNTIME_INFO,
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.resolve_llm_method",
        lambda _: ("langchain", None),
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.parse_llm_method_from_args",
        lambda _: "langchain",
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.resolve_mcp_config_path",
        lambda *a, **_kw: "/fake/.mcp.json",
    )
    # Keep the langchain permission-wiring branch hermetic: skip the real
    # adapter capability probe and the on-disk permission-config load so wiring
    # tests never touch langchain internals or the user's ``.icoder`` layers.
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder._assert_tool_interceptors_supported",
        lambda: None,
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config",
        lambda _project_dir: PermissionConfig(),
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_skills",
        lambda _: [],
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.register_skill_commands",
        lambda registry, skills, provider, **kwargs: [],
    )


def _patch_all_icoder_deps(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> list[AppCore]:
    """Patch deps and return list that will capture AppCore instances."""
    from mcp_coder.icoder.ui.app import ICoderApp

    captured_app_core: list[AppCore] = []

    def capturing_init(self: object, app_core: object, **kwargs: object) -> None:
        captured_app_core.append(app_core)  # type: ignore[arg-type]

    monkeypatch.setattr(ICoderApp, "__init__", capturing_init)
    monkeypatch.setattr(ICoderApp, "run", lambda self: None)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.setup_icoder_environment",
        lambda *_a, **_kw: FAKE_RUNTIME_INFO,
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.resolve_llm_method",
        lambda _: ("claude", None),
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.parse_llm_method_from_args",
        lambda _: "claude",
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.resolve_mcp_config_path",
        lambda *a, **_kw: None,
    )
    # The permission config now loads for every provider (D9); keep it off the
    # user's real ``.icoder`` layers.
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config",
        lambda _project_dir: PermissionConfig(),
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_skills",
        lambda _: [],
    )
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.register_skill_commands",
        lambda registry, skills, provider, **kwargs: [],
    )
    return captured_app_core


@pytest.fixture(autouse=True)
def _no_store_session() -> Generator[None, None, None]:
    """Prevent store_session from writing to disk in all icoder tests."""
    with patch(
        "mcp_coder.icoder.core.app_core.store_session",
        return_value="/fake/path.json",
    ):
        yield


@pytest.fixture
def fake_llm() -> FakeLLMService:
    """Provide a FakeLLMService instance."""
    return FakeLLMService()


@pytest.fixture
def event_log(tmp_path: Path) -> Generator[EventLog, None, None]:
    """Provide an EventLog writing to a temp directory."""
    with EventLog(logs_dir=tmp_path) as log:
        yield log


@pytest.fixture
def app_core(fake_llm: FakeLLMService, event_log: EventLog) -> AppCore:
    """Provide an AppCore with fake dependencies."""
    return AppCore(llm_service=fake_llm, event_log=event_log, runtime_info=None)
