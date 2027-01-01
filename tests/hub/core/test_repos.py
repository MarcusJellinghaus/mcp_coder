"""Tests for hub.core.repos: registry lookups, config.toml loading."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mcp_coder.hub.core import footer
from mcp_coder.hub.core import repos as repos_module
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.diagnostics import build_diagnostics
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.model import HubSnapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.repos import (
    ConfigProblem,
    RegistryLoader,
    RepoName,
    RepoRef,
    RepoRegistry,
    load_registry,
)
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.utils import user_config
from tests.hub.builders import NOW

GOOD_CONFIG = """
[coordinator.repos.coder]
repo_url = "https://github.com/Owner/Coder.git"
executor_job_path = "Jobs/coder"
auto_merge = true
update_issue_labels = false
post_issue_comments = false

[coordinator.repos.utils]
repo_url = "https://github.com/owner/utils"
"""


def _ref(name: str, full_name: str, order: int) -> RepoRef:
    return RepoRef(
        name=RepoName(name),
        full_name=full_name,
        repo_url=f"https://github.com/{full_name}",
        executor_job_path=None,
        order=order,
        auto_merge=False,
        update_issue_labels=True,
        post_issue_comments=True,
    )


REGISTRY = RepoRegistry(
    refs=(_ref("coder", "owner/repo", 0), _ref("utils", "Owner/Utils", 1)),
    errors={RepoName("broken"): "missing repo_url"},
)


def test_by_name() -> None:
    ref = REGISTRY.by_name("utils")
    assert ref is not None
    assert ref.full_name == "Owner/Utils"
    assert REGISTRY.by_name("broken") is None
    assert REGISTRY.by_name("Utils") is None


def test_by_full_name_is_casefolded() -> None:
    ref = REGISTRY.by_full_name("OWNER/REPO")
    assert ref is not None
    assert ref.name == "coder"
    assert REGISTRY.by_full_name("owner/utils") is REGISTRY.refs[1]
    assert REGISTRY.by_full_name("owner/other") is None


def test_canonical_key_uses_registry_spelling() -> None:
    assert REGISTRY.canonical_key("OWNER/Repo", 5) == ("owner/repo", 5)
    assert REGISTRY.canonical_key("owner/utils", 7) == ("Owner/Utils", 7)
    assert REGISTRY.canonical_key("owner/unknown", 5) is None


def test_empty_registry() -> None:
    registry = RepoRegistry()
    assert registry.refs == ()
    assert not registry.errors
    assert registry.by_name("coder") is None


@pytest.fixture(name="config_path")
def fixture_config_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A temporary config.toml path (not created) used by ``user_config``."""
    path = tmp_path / "config.toml"
    monkeypatch.setattr(user_config, "get_config_file_path", lambda: path)
    return path


def _write(path: Path, text: str, mtime: float) -> None:
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_load_registry_reads_sections_in_order(config_path: Path) -> None:
    config_path.write_text(GOOD_CONFIG, encoding="utf-8")
    registry = load_registry()
    assert not registry.errors
    assert registry.refs == (
        RepoRef(
            name=RepoName("coder"),
            full_name="Owner/Coder",
            repo_url="https://github.com/Owner/Coder.git",
            executor_job_path="Jobs/coder",
            order=0,
            auto_merge=True,
            update_issue_labels=False,
            post_issue_comments=False,
        ),
        RepoRef(
            name=RepoName("utils"),
            full_name="owner/utils",
            repo_url="https://github.com/owner/utils",
            executor_job_path=None,
            order=1,
            auto_merge=False,
            update_issue_labels=True,
            post_issue_comments=True,
        ),
    )


def test_load_registry_reads_issue_conversation_default_false(
    config_path: Path,
) -> None:
    config_path.write_text(
        GOOD_CONFIG.replace(
            "post_issue_comments = false\n",
            "post_issue_comments = false\nissue_conversation = true\n",
        ),
        encoding="utf-8",
    )
    registry = load_registry()
    coder = registry.by_name("coder")
    utils = registry.by_name("utils")
    assert coder is not None and coder.issue_conversation is True
    assert utils is not None and utils.issue_conversation is False


def test_section_without_repo_url_is_an_error(config_path: Path) -> None:
    config_path.write_text(
        GOOD_CONFIG + '\n[coordinator.repos.broken]\nexecutor_job_path = "x"\n',
        encoding="utf-8",
    )
    registry = load_registry()
    assert registry.errors == {RepoName("broken"): "repo_url missing"}
    assert [ref.name for ref in registry.refs] == ["coder", "utils"]


def test_wrongly_typed_flag_is_an_error(config_path: Path) -> None:
    config_path.write_text(
        GOOD_CONFIG
        + '\n[coordinator.repos.bad]\nrepo_url = "https://github.com/o/bad"\n'
        'auto_merge = "yes"\n',
        encoding="utf-8",
    )
    registry = load_registry()
    assert set(registry.errors) == {RepoName("bad")}
    assert "auto_merge" in registry.errors[RepoName("bad")]
    assert registry.by_name("bad") is None
    assert registry.by_name("utils") is not None


def test_local_path_is_read_as_path(config_path: Path) -> None:
    config_path.write_text(
        '[coordinator.repos.coder]\nrepo_url = "https://github.com/o/coder"\n'
        'local_path = "C:/clones/coder"\n',
        encoding="utf-8",
    )
    ref = load_registry().by_name("coder")
    assert ref is not None
    assert ref.local_path == Path("C:/clones/coder")


@pytest.mark.parametrize("extra", ["", 'local_path = ""\n'])
def test_absent_or_empty_local_path_is_none(config_path: Path, extra: str) -> None:
    config_path.write_text(
        '[coordinator.repos.coder]\nrepo_url = "https://github.com/o/coder"\n' + extra,
        encoding="utf-8",
    )
    ref = load_registry().by_name("coder")
    assert ref is not None
    assert ref.local_path is None


def test_wrongly_typed_local_path_is_an_error(config_path: Path) -> None:
    config_path.write_text(
        '[coordinator.repos.bad]\nrepo_url = "https://github.com/o/bad"\n'
        "local_path = 5\n",
        encoding="utf-8",
    )
    registry = load_registry()
    assert set(registry.errors) == {RepoName("bad")}
    assert "local_path" in registry.errors[RepoName("bad")]
    assert registry.refs == ()


def test_invalid_repo_url_is_an_error(config_path: Path) -> None:
    config_path.write_text(
        '[coordinator.repos.bad]\nrepo_url = "not a url"\n', encoding="utf-8"
    )
    registry = load_registry()
    assert registry.refs == ()
    assert set(registry.errors) == {RepoName("bad")}


def test_missing_config_gives_empty_registry(config_path: Path) -> None:
    assert not config_path.exists()
    assert load_registry() == RepoRegistry()


def test_unparseable_config_raises(config_path: Path) -> None:
    config_path.write_text("[coordinator.repos.x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_registry()


def _count_loads(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    real = repos_module.load_registry

    def counting() -> RepoRegistry:
        calls.append(1)
        return real()

    monkeypatch.setattr(repos_module, "load_registry", counting)
    return calls


def test_loader_reloads_only_on_mtime_change(
    monkeypatch: pytest.MonkeyPatch, config_path: Path
) -> None:
    _write(config_path, GOOD_CONFIG, 1_000_000)
    calls = _count_loads(monkeypatch)
    loader = RegistryLoader()
    first, error = loader.current()
    assert error is None
    assert [ref.name for ref in first.refs] == ["coder", "utils"]
    assert loader.current()[0] is first
    assert len(calls) == 1

    _write(
        config_path,
        '[coordinator.repos.solo]\nrepo_url = "https://github.com/o/solo"\n',
        1_000_100,
    )
    second, error = loader.current()
    assert error is None
    assert [ref.name for ref in second.refs] == ["solo"]
    assert len(calls) == 2


def test_loader_unparseable_at_start(config_path: Path) -> None:
    config_path.write_text("[coordinator.repos.x\n", encoding="utf-8")
    registry, error = RegistryLoader().current()
    assert registry == RepoRegistry()
    assert error is not None


def test_loader_keeps_previous_registry_on_parse_error(config_path: Path) -> None:
    _write(config_path, GOOD_CONFIG, 1_000_000)
    loader = RegistryLoader()
    good, _ = loader.current()
    _write(config_path, "[coordinator.repos.x\n", 1_000_100)
    registry, error = loader.current()
    assert registry is good
    assert error is not None
    _write(config_path, GOOD_CONFIG, 1_000_200)
    assert loader.current()[1] is None


def test_loader_without_config_file(config_path: Path) -> None:
    assert RegistryLoader().current() == (RepoRegistry(), None)
    assert not config_path.exists()


@pytest.mark.parametrize(
    ("content", "line"),
    [
        ("[coordinator]\na = 1\nb = = 2\nc = 3\n", 3),
        ('a = """unterminated', None),
    ],
    ids=["line", "end-of-document"],
)
def test_loader_problem_names_file_and_line(
    config_path: Path, content: str, line: int | None
) -> None:
    config_path.write_text(content, encoding="utf-8")
    _, problem = RegistryLoader().current()
    assert problem is not None
    assert problem.file == config_path
    assert problem.line == line
    assert str(config_path) in problem.message


SECRET = "made_up_secret_zq81"


def _publish(
    registry: RepoRegistry,
    problem: ConfigProblem | None,
    settings: Settings,
) -> HubSnapshot:
    """Return the snapshot, footer included, a hub would publish."""
    state = StateView(
        issues={},
        row_facts={},
        global_facts={},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )
    inputs = PublishInputs(
        state=state,
        registry=registry,
        config_error=problem,
        settings=settings,
        options=HubOptions(),
        now=NOW,
    )
    registries = Registries(
        selectors=[],
        contributors=[],
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=footer.SEGMENTS,
    )
    return build_snapshot(inputs, registries)[0]


def _shown_text(snapshot: HubSnapshot, settings: Settings) -> str:
    """Return everything a user can read off the footer and the diagnostics."""
    texts = [f"{item.text}\n{item.tooltip}" for item in snapshot.footer]
    texts.append(build_diagnostics(snapshot, "about", None, settings, COLUMNS))
    return "\n".join(texts)


@pytest.mark.parametrize(
    "content",
    [
        f"[github]\ntoken = {SECRET}\n",
        f"[github]\n{SECRET} = 1\n{SECRET} = 2\n",
        f"[{SECRET}]\na = 1\n[{SECRET}]\nb = 2\n",
    ],
    ids=["value", "key", "table"],
)
def test_broken_file_content_is_never_shown(config_path: Path, content: str) -> None:
    config_path.write_text(content, encoding="utf-8")
    registry, problem = RegistryLoader().current()
    assert problem is not None
    settings = Settings({})
    snapshot = _publish(registry, problem, settings)
    assert any(item.text.startswith("config error") for item in snapshot.footer)
    assert SECRET not in problem.message
    assert SECRET not in _shown_text(snapshot, settings)


def test_wrongly_typed_secret_is_never_shown(config_path: Path) -> None:
    config_path.write_text(
        '[coordinator.repos.bad]\nrepo_url = "https://github.com/o/bad"\n'
        f'auto_merge = "{SECRET}"\n',
        encoding="utf-8",
    )
    registry, problem = RegistryLoader().current()
    assert problem is None
    error = registry.errors[RepoName("bad")]
    settings = Settings({"repos": {"bad": {"show": True}}})
    snapshot = _publish(registry, problem, settings)
    assert snapshot.repos[RepoName("bad")].error == error
    last_fetch = next(i for i in snapshot.footer if i.id == "last_fetch")
    assert last_fetch.tooltip is not None and error in last_fetch.tooltip
    assert SECRET not in _shown_text(snapshot, settings)
