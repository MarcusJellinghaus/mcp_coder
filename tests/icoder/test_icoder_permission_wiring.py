"""Permission-gateway startup wiring + bypass guards (Step 5 of I2.3, TDD).

Three concerns are covered here:

* **Wiring** — ``execute_icoder`` loads the permission config once, constructs
  the gateway, injects its interceptor into ``MCPManager``, and hands the *same*
  gateway to ``RealLLMService`` (only on the ``langchain`` + ``mcp_config``
  path). The config is loaded for every provider (skills resolve ``@group``/
  ``use:`` against it), but outside that path ``gateway`` stays ``None`` and
  ``permission_degraded`` stays ``False``.
* **Ordering** — the adapter capability check fires *before* ``MCPManager``
  builds tools, so a ``<0.3.0`` adapter yields the clear ``ImportError`` rather
  than the raw ``TypeError`` at the first ``convert_...(tool_interceptors=...)``
  call.
* **Bypass guard (Decision D1)** — iCoder can never reach the un-instrumented
  ``convert_...`` site: site 3 (the ``run_agent_stream`` inline loader) is
  skipped whenever tools are supplied. The former site 2 (the non-stream
  ``run_agent``'s own loader) no longer exists — ``run_agent`` is now a thin
  drainer of ``run_agent_stream`` — so that half of the guard is structurally
  trivial, but the test is kept: it still pins the stream-only iCoder path.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mcp_coder.icoder.permissions import Matcher, PermissionConfig, ScenarioBlock
from mcp_coder.icoder.permissions.skill_tools import SkillToolsBlock
from tests.icoder.conftest import (
    _patch_all_icoder_deps,
    make_icoder_args,
    patch_icoder_deps,
)

# ======================================================================
# Helpers
# ======================================================================


def _install_fake_manager(
    monkeypatch: pytest.MonkeyPatch, captured: list[dict[str, Any]]
) -> None:
    """Patch ``MCPManager`` so no real thread/loop starts; capture ctor args."""

    def fake_init(
        self: object, server_config: object, tool_interceptors: object = None
    ) -> None:
        captured.append(
            {"server_config": server_config, "tool_interceptors": tool_interceptors}
        )
        object.__setattr__(self, "_server_names", [])
        object.__setattr__(self, "_server_config", server_config)
        object.__setattr__(self, "_cached_tools", None)
        object.__setattr__(self, "_client", None)
        object.__setattr__(self, "_tool_counts", {})
        object.__setattr__(self, "_loop", None)
        object.__setattr__(self, "_thread", None)

    monkeypatch.setattr("mcp_coder.cli.commands.icoder.MCPManager.__init__", fake_init)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.MCPManager.close", lambda self: None
    )


def _capture_llm_kwargs(
    monkeypatch: pytest.MonkeyPatch, captured: list[dict[str, Any]]
) -> None:
    """Patch ``RealLLMService.__init__`` to record its keyword arguments."""

    def fake_init(self: object, **kwargs: Any) -> None:
        captured.append(kwargs)

    monkeypatch.setattr(
        "mcp_coder.icoder.services.llm_service.RealLLMService.__init__", fake_init
    )


class _FakeMCPManager:
    """Minimal MCP manager stand-in: tools are their own canonical names."""

    def __init__(self, tool_names: list[str]) -> None:
        self._tools = list(tool_names)

    def tools(self) -> list[str]:
        return self._tools

    def canonical_name(self, tool: str) -> str | None:
        return tool


# ======================================================================
# Wiring
# ======================================================================


def test_icoder_loads_permission_config_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``load_permission_config`` is called exactly once with ``project_dir``."""
    from mcp_coder.cli.commands.icoder import execute_icoder

    (tmp_path / "logs").mkdir()
    patch_icoder_deps(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder._load_mcp_server_config",
        lambda *_a, **_kw: {"srv": {"transport": "stdio"}},
    )
    _install_fake_manager(monkeypatch, [])

    calls: list[Path] = []

    def fake_load(project_dir: Path) -> PermissionConfig:
        calls.append(project_dir)
        return PermissionConfig()

    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config", fake_load
    )

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 0
    assert calls == [Path(str(tmp_path)).resolve()]


def test_icoder_injects_interceptor_into_manager(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Manager gets ``[gateway.interceptor]``; gateway + engine reach the service."""
    from mcp_coder.cli.commands.icoder import execute_icoder

    (tmp_path / "logs").mkdir()
    patch_icoder_deps(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder._load_mcp_server_config",
        lambda *_a, **_kw: {"srv": {"transport": "stdio"}},
    )

    created: list[Any] = []

    class _FakeGateway:
        def __init__(self, config: Any, approval_engine: Any = None) -> None:
            self.config = config
            self.approval_engine = approval_engine
            self.interceptor = object()  # stable sentinel identity
            created.append(self)

    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.LangchainEnforcementGateway", _FakeGateway
    )

    manager_calls: list[dict[str, Any]] = []
    _install_fake_manager(monkeypatch, manager_calls)
    llm_calls: list[dict[str, Any]] = []
    _capture_llm_kwargs(monkeypatch, llm_calls)

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 0
    assert len(created) == 1
    gateway = created[0]
    assert len(manager_calls) == 1
    assert manager_calls[0]["tool_interceptors"] == [gateway.interceptor]
    assert len(llm_calls) == 1
    assert llm_calls[0]["gateway"] is gateway
    # One engine, injected into the gateway and forwarded to the service as the
    # provider's approval bridge (identity, not equality).
    assert gateway.approval_engine is not None
    assert llm_calls[0]["approval_bridge"] is gateway.approval_engine


def test_icoder_no_gateway_without_langchain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Non-langchain provider -> config is loaded (D9), but no gateway/manager."""
    from mcp_coder.cli.commands.icoder import execute_icoder

    (tmp_path / "logs").mkdir()
    patch_icoder_deps(monkeypatch, tmp_path)
    # Force the claude provider with no MCP config: the langchain branch is skipped.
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

    load_calls: list[Path] = []

    def fake_load(project_dir: Path) -> PermissionConfig:
        load_calls.append(project_dir)
        return PermissionConfig()

    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config", fake_load
    )
    manager_calls: list[dict[str, Any]] = []
    _install_fake_manager(monkeypatch, manager_calls)
    llm_calls: list[dict[str, Any]] = []
    _capture_llm_kwargs(monkeypatch, llm_calls)

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 0
    assert load_calls == [Path(str(tmp_path)).resolve()]
    assert manager_calls == []
    assert len(llm_calls) == 1
    assert llm_calls[0]["gateway"] is None
    assert llm_calls[0]["mcp_manager"] is None


def test_icoder_degraded_config_no_banner_off_langchain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Claude provider + degraded config -> ``permission_degraded`` stays False (D12).

    The banner claims MCP calls are being denied, which is false where nothing
    is enforced, so the flag is only surfaced on the langchain gate.
    """
    from mcp_coder.cli.commands.icoder import execute_icoder

    (tmp_path / "logs").mkdir()
    captured_app_core = _patch_all_icoder_deps(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config",
        lambda _project_dir: PermissionConfig(degraded=True, errors=("bad",)),
    )

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 0
    assert len(captured_app_core) == 1
    assert captured_app_core[0].permission_degraded is False


def test_icoder_skill_refs_resolve_off_langchain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Claude provider: ``@group`` and ``use:`` skills resolve against the config.

    Without ``groups``/``scenarios`` reaching ``build_frame`` both skills would
    be blocked (unknown ref / unknown scenario).
    """
    from mcp_coder.cli.commands.icoder import execute_icoder
    from mcp_coder.icoder.skills import ClaudeSkill

    (tmp_path / "logs").mkdir()
    _patch_all_icoder_deps(monkeypatch, tmp_path)
    member = Matcher(server="srv", tool="read")
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.load_permission_config",
        lambda _project_dir: PermissionConfig(
            groups={"reads": (member,)},
            scenarios={"reader": ScenarioBlock(base="inherit", allow=(member,))},
        ),
    )
    skills = [
        ClaudeSkill(
            name="group_skill",
            description="d",
            prompt_template="body",
            tools_block=SkillToolsBlock(base="none", allow=("@reads",)),
        ),
        ClaudeSkill(
            name="scenario_skill",
            description="d",
            prompt_template="body",
            tools_block=SkillToolsBlock(base=None, use="reader"),
        ),
    ]
    monkeypatch.setattr("mcp_coder.cli.commands.icoder.load_skills", lambda _: skills)
    reasons: dict[str, str | None] = {}

    def fake_register(
        registry: object,
        skills: object,
        provider: object,
        disabled_reasons: dict[str, str | None],
    ) -> list[object]:
        reasons.update(disabled_reasons)
        return []

    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder.register_skill_commands", fake_register
    )

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 0
    assert reasons == {"group_skill": None, "scenario_skill": None}


def test_icoder_asserts_adapter_capability_before_manager(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The capability check precedes ``MCPManager`` construction (ordering fix).

    With ``_assert_tool_interceptors_supported`` patched to raise ``ImportError``,
    the manager (patched) is **never** constructed — proving the check runs before
    the first ``convert_...(tool_interceptors=...)`` the manager would trigger.
    """
    from mcp_coder.cli.commands.icoder import execute_icoder

    (tmp_path / "logs").mkdir()
    patch_icoder_deps(monkeypatch, tmp_path)
    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder._load_mcp_server_config",
        lambda *_a, **_kw: {"srv": {"transport": "stdio"}},
    )
    manager_calls: list[dict[str, Any]] = []
    _install_fake_manager(monkeypatch, manager_calls)

    def _boom() -> None:
        raise ImportError("requires langchain-mcp-adapters>=0.3.0")

    monkeypatch.setattr(
        "mcp_coder.cli.commands.icoder._assert_tool_interceptors_supported", _boom
    )

    result = execute_icoder(make_icoder_args(tmp_path))

    assert result == 1  # ImportError caught by the top-level CLI boundary
    assert manager_calls == []  # manager never reached


# ======================================================================
# Bypass guard (Decision D1)
# ======================================================================


def test_icoder_stream_always_provides_manager_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """iCoder always hands ``prompt_llm_stream`` non-None tools (never site 3).

    The ``run_agent_stream`` inline loader (site 3) only runs when ``tools is
    None``; because ``RealLLMService`` always supplies the manager's tools, the
    inline loader is structurally unreachable from iCoder.
    """
    from mcp_coder.icoder.services.llm_service import RealLLMService

    captured: dict[str, Any] = {}

    def mock_stream(question: str, **kwargs: Any) -> Any:
        captured.update(kwargs)
        yield {"type": "done"}

    monkeypatch.setattr(
        "mcp_coder.icoder.services.llm_service.prompt_llm_stream", mock_stream
    )
    service = RealLLMService(
        provider="langchain",
        mcp_manager=_FakeMCPManager(["mcp__srv__a", "mcp__srv__b"]),  # type: ignore[arg-type]
        project_dir="/test/project",
    )

    list(service.stream("hi"))

    assert captured["tools"] is not None
    assert captured["tools"] == ["mcp__srv__a", "mcp__srv__b"]


def test_icoder_path_is_stream_only_never_run_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Driving ``RealLLMService.stream`` never invokes the non-stream ``run_agent``.

    ``run_agent`` is reachable only via the non-stream ``prompt_llm`` path.
    iCoder streams, so its turn routes ``RealLLMService.stream`` ->
    ``prompt_llm_stream`` -> ``ask_langchain_stream`` and can never reach
    ``run_agent``. Now that ``run_agent`` is a thin drainer of
    ``run_agent_stream`` it has no ``convert_...`` loader of its own, so this
    guard is structurally trivial — it is kept as a regression pin on the
    stream-only path.
    """
    from mcp_coder.icoder.services.llm_service import RealLLMService

    # Avoid an ambient provider override leaking from the environment.
    monkeypatch.delenv("MCP_CODER_LLM_PROVIDER", raising=False)

    reached: list[bool] = []

    async def _boom_run_agent(*_a: Any, **_k: Any) -> Any:
        reached.append(True)
        raise AssertionError("run_agent must be unreachable from iCoder")

    monkeypatch.setattr(
        "mcp_coder.llm.providers.langchain.agent.run_agent", _boom_run_agent
    )

    def fake_stream(question: str, **_kwargs: Any) -> Any:
        # Mirrors the real langchain stream entry, which uses run_agent_stream.
        yield {"type": "done", "session_id": "sess-1"}

    monkeypatch.setattr(
        "mcp_coder.llm.providers.langchain.ask_langchain_stream", fake_stream
    )

    service = RealLLMService(
        provider="langchain",
        mcp_config="/fake/.mcp.json",
        mcp_manager=_FakeMCPManager(["mcp__srv__a"]),  # type: ignore[arg-type]
        project_dir="/test/project",
    )

    events = list(service.stream("hi"))

    assert any(e["type"] == "done" for e in events)
    assert reached == []
