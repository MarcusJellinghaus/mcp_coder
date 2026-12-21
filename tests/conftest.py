"""Global test configuration and shared fixtures for all tests."""

import contextlib
import logging
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Generator, Iterable
from importlib.resources.abc import Traversable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import git
import pytest

# Marker group check: with MCP_CODER_GROUP_SKIP_CHECK=1, every registered
# ``*integration`` marker named positively in ``-m`` must have at least one
# test that passed or failed; otherwise the run fails. Off by default, because
# local runs where a whole group skips (missing tool or credentials) must stay
# green.
GROUP_SKIP_CHECK_ENV = "MCP_CODER_GROUP_SKIP_CHECK"
_ran_markers: set[str] = set()  # keyword names of tests that passed or failed


def _marker_terms(expr: str) -> tuple[set[str], set[str]]:
    """Split a ``-m`` expression into (positive, negated) names.

    ``and``, ``or`` and ``not`` are dropped; a name right after ``not`` is
    negated, every other name is positive.
    """
    positive: set[str] = set()
    negated: set[str] = set()
    previous = ""
    for token in re.findall(r"\w+", expr):
        if token not in {"and", "or", "not"}:
            (negated if previous == "not" else positive).add(token)
        previous = token
    return positive, negated


def _integration_markers(ini_markers: Iterable[str]) -> set[str]:
    """Return the names of registered markers ending in ``integration``.

    Args:
        ini_markers: ``"name: description"`` lines, as ``getini("markers")``.
    """
    names = (line.split(":", 1)[0].strip() for line in ini_markers)
    return {name for name in names if name.endswith("integration")}


def _unrun_groups(markexpr: str, registered: set[str], ran: set[str]) -> list[str]:
    """Return registered markers named positively in ``markexpr`` that ran no test.

    Skips never count as run, so "only skips" and "nothing collected" are both
    reported. Names that are not registered markers (e.g. the
    ``tests/integration/`` package) are ignored.
    """
    positive, _negated = _marker_terms(markexpr)
    return sorted((positive & registered) - ran)


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Record the keyword names of a test that passed (call) or failed (any phase).

    Under xdist the controller receives every worker's reports, with keywords.
    """
    if (report.when == "call" and report.passed) or report.failed:
        _ran_markers.update(report.keywords)


def pytest_sessionfinish(session: pytest.Session) -> None:
    """Fail an OK run when a selected marker group ran no test.

    Active only with MCP_CODER_GROUP_SKIP_CHECK=1, and only on the controller
    (no ``workerinput``): it alone sees the reports of every xdist worker.
    """
    config = session.config
    if os.environ.get(GROUP_SKIP_CHECK_ENV) != "1" or hasattr(config, "workerinput"):
        return
    unrun = _unrun_groups(
        config.option.markexpr or "",
        _integration_markers(config.getini("markers")),
        _ran_markers,
    )
    reporter = config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        for group in unrun:
            reporter.write_line(
                f"{GROUP_SKIP_CHECK_ENV}: marker group {group} is selected by -m, "
                "but no test in it passed or failed"
            )
    if unrun and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture
def labels_config_path() -> Path | Traversable:
    """Get the path to the labels configuration file."""
    from mcp_coder.config.label_config import get_labels_config_path

    return get_labels_config_path()


@pytest.fixture
def git_repo(tmp_path: Path) -> tuple[git.Repo, Path]:
    """Create clean, empty git repository for testing.

    Args:
        tmp_path: Pytest temporary directory fixture

    Returns:
        tuple[Repo, Path]: Git repository object and path to project directory
    """
    project_dir = tmp_path / "test_project"
    project_dir.mkdir()

    # Initialize git repository
    repo = git.Repo.init(project_dir)

    # Configure git user (required for commits)
    setup_git_config(repo)

    return repo, project_dir


@pytest.fixture
def github_remote_repo(
    git_repo: tuple[git.Repo, Path], monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Git repository with a GitHub ``origin`` remote and a dummy token.

    Lets real GitHub manager constructors run without network access.

    Returns:
        Path to the project directory.
    """
    repo, project_dir = git_repo
    repo.create_remote("origin", "https://github.com/owner/repo.git")
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    return project_dir


def setup_git_config(repo: git.Repo) -> None:
    """Configure git user for repository.

    Args:
        repo: Git repository object to configure
    """
    with repo.config_writer() as config:
        config.set_value("user", "name", "Test User")
        config.set_value("user", "email", "test@example.com")


class BareRemote:
    """Bare ``origin`` with ``local`` and ``foreign`` clones on branch ``feature``.

    ``main`` holds one commit and ``feature`` one more. ``local`` is the checkout
    under test; ``foreign`` plays someone else pushing to the same remote.

    Attributes:
        local: Clone under test.
        local_dir: Path of the ``local`` checkout.
        foreign: Clone standing in for another person.
    """

    def __init__(self, root: Path) -> None:
        """Create the bare repo, seed its branches and clone it twice.

        Args:
            root: Empty directory to create the repositories in.
        """
        bare_dir = root / "remote.git"
        self._bare = git.Repo.init(bare_dir, bare=True, initial_branch="main")

        seed = git.Repo.clone_from(bare_dir, root / "seed")
        setup_git_config(seed)
        seed.git.checkout("-b", "main")
        self._commit(seed, "base")
        seed.git.push("-u", "origin", "main")
        seed.git.checkout("-b", "feature")
        self._commit(seed, "feat1")
        seed.git.push("-u", "origin", "feature")
        seed.close()

        self.local_dir = root / "local"
        self.local = git.Repo.clone_from(bare_dir, self.local_dir, branch="feature")
        setup_git_config(self.local)
        self.foreign = git.Repo.clone_from(bare_dir, root / "foreign", branch="feature")
        setup_git_config(self.foreign)

    @staticmethod
    def _commit(repo: git.Repo, name: str) -> str:
        """Commit a new file called ``<name>.txt`` and return the commit's SHA."""
        Path(repo.working_dir, f"{name}.txt").write_text(name, encoding="utf-8")
        repo.git.add(f"{name}.txt")
        repo.git.commit("-m", name)
        return repo.head.commit.hexsha

    def commit_local(self, name: str) -> str:
        """Commit a new file in ``local`` without pushing it."""
        return self._commit(self.local, name)

    def push_foreign(self, name: str) -> str:
        """Commit and push from ``foreign`` to ``feature``."""
        sha = self._commit(self.foreign, name)
        self.foreign.git.push("origin", "feature")
        return sha

    def rewrite_remote(self) -> str:
        """Rewrite ``feature`` on the remote, as someone else's rebase would.

        The message changes because ``--no-edit`` alone can reproduce the same
        SHA within the same second.
        """
        self.foreign.git.commit("--amend", "-m", "rewritten by someone else")
        self.foreign.git.push("--force", "origin", "feature")
        return self.foreign.head.commit.hexsha

    def move_base(self, name: str) -> str:
        """Commit and push to ``main`` from ``foreign``, then return to ``feature``."""
        self.foreign.git.checkout("main")
        sha = self._commit(self.foreign, name)
        self.foreign.git.push("origin", "main")
        self.foreign.git.checkout("feature")
        return sha

    def remote_sha(self, branch: str = "feature") -> str:
        """Return the branch's SHA in the bare repo."""
        return str(self._bare.git.rev_parse(f"refs/heads/{branch}"))

    def remote_log(self, branch: str = "feature") -> list[str]:
        """Return the branch's SHAs in the bare repo, newest first."""
        return str(self._bare.git.rev_list(f"refs/heads/{branch}")).split()

    def close(self) -> None:
        """Close all repositories."""
        for repo in (self.local, self.foreign, self._bare):
            repo.close()


@pytest.fixture
def bare_remote(tmp_path: Path) -> Generator[BareRemote, None, None]:
    """Provide a bare remote with two clones of its ``feature`` branch.

    Args:
        tmp_path: Pytest temporary directory fixture

    Yields:
        BareRemote: The remote, its clones and helpers to move them.
    """
    remote = BareRemote(tmp_path)
    yield remote
    remote.close()


@pytest.fixture
def fake_npm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put an npm-style launcher ``fakenpm`` on PATH.

    ``fakenpm <name> [args...]`` runs ``scripts/<name>.py`` with the current
    interpreter, so steps can use shell-safe argv such as ``["fakenpm", "lint"]``.

    Returns:
        The ``scripts`` directory the test writes ``<name>.py`` files into.
    """
    bin_dir = tmp_path / "bin"
    scripts_dir = tmp_path / "scripts"
    bin_dir.mkdir()
    scripts_dir.mkdir()
    if sys.platform == "win32":
        (bin_dir / "fakenpm.cmd").write_text(
            f'@"{sys.executable}" "%~dp0..\\scripts\\%1.py" %*\r\n', encoding="utf-8"
        )
    else:
        launcher = bin_dir / "fakenpm"
        launcher.write_text(
            f"#!{sys.executable}\n"
            "import pathlib, runpy, sys\n"
            "script = pathlib.Path(__file__).resolve().parent.parent / 'scripts'\n"
            "sys.argv = sys.argv[1:]\n"
            "runpy.run_path(str(script / (sys.argv[0] + '.py')), run_name='__main__')\n",
            encoding="utf-8",
        )
        launcher.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))
    return scripts_dir


@pytest.fixture(autouse=True)
def reset_logging() -> Generator[None, None, None]:
    """Reset logging configuration before and after each test.

    This fixture automatically runs for every test to prevent test pollution
    from logging configuration changes. It ensures each test starts with
    a clean logging state.
    """
    # Store initial logging state
    root_logger = logging.getLogger()
    initial_level = root_logger.level
    initial_handlers = root_logger.handlers[:]

    yield  # Run the test

    # Restore logging state after test
    # Close and remove all handlers to prevent resource leaks
    for handler in root_logger.handlers[:]:
        handler.close()
        root_logger.removeHandler(handler)

    # Restore original handlers and level
    for handler in initial_handlers:
        root_logger.addHandler(handler)
    root_logger.setLevel(initial_level)


@pytest.fixture(autouse=True)
def reset_workflow_context() -> Generator[None, None, None]:
    """Clear the workflow context variable around every test (it outlives a test on a worker)."""
    from mcp_coder.llm.run_context import set_workflow

    set_workflow(None)
    yield
    set_workflow(None)


@pytest.fixture
def phase_lines(
    caplog: pytest.LogCaptureFixture,
) -> Callable[[], list[dict[str, str]]]:
    """Return a reader of the phase lines logged so far (INFO captured).

    Each ``phase=...`` record is parsed into a dict of its ``key=value``
    pairs (``phase``, ``event``, ``status``, ``duration_s``, ``workflow``,
    ``step``).
    """
    caplog.set_level(logging.INFO, logger="mcp_coder.workflow_utils.phase_log")

    def _read() -> list[dict[str, str]]:
        lines: list[dict[str, str]] = []
        for record in caplog.records:
            msg = record.getMessage()
            if msg.startswith("phase="):
                lines.append(dict(kv.split("=", 1) for kv in msg.split()))
        return lines

    return _read


@pytest.fixture(autouse=True)
def _resolvable_formatter(
    request: pytest.FixtureRequest,
) -> Generator[None, None, None]:
    """Let toolkit loads and formatter pre-flights pass in bare project dirs.

    Patches the toolkit verify behind check_formatter_config to report
    nothing. Unless the test is marked
    ``real_toolkit_config``, also supplies ``toolkit = "mcp-tools-py"`` where
    no config names a toolkit, and makes the registry lookup return
    PythonToolkit, so tests never depend on installed mcp_coder.toolkits
    entry-point metadata. Tests of the helpers and of the registry re-patch
    them.

    Uses patch() rather than monkeypatch: requesting monkeypatch here would
    delay its teardown past cleanup_test_artifacts, which then runs with the
    test's own monkeypatches (e.g. of Path.iterdir) still applied.
    """
    from mcp_tools_py.toolkit import PythonToolkit

    from mcp_coder.config.toml_utils import find_mcp_coder_table as real_find

    def _with_toolkit(project_dir: Path, table: str) -> tuple[str, Any] | None:
        found = real_find(project_dir, table)
        if table != "toolkit":
            return found
        if found is None:
            return ("pyproject.toml", {"toolkit": "mcp-tools-py"})
        source, raw = found
        if isinstance(raw, dict) and "toolkit" not in raw:
            return (source, {**raw, "toolkit": "mcp-tools-py"})
        return found

    real = request.node.get_closest_marker("real_toolkit_config") is not None
    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch(
                "mcp_coder.workflow_steps.commit.verify_toolkit",
                lambda _l, _p, _a: [],
            )
        )
        if not real:
            stack.enter_context(
                patch(
                    "mcp_coder.utils.toolkit_runner.find_mcp_coder_table",
                    _with_toolkit,
                )
            )
            stack.enter_context(
                patch(
                    "mcp_coder.utils.toolkit_runner._toolkit_class",
                    lambda _name: PythonToolkit,
                )
            )
        yield


@pytest.fixture(autouse=True)
def formatter_mocks(
    request: pytest.FixtureRequest,
) -> Generator[SimpleNamespace, None, None]:
    """Replace run_formatters / format_best_effort in every importing mcp_coder module.

    Scans ``sys.modules`` and patches each ``mcp_coder.*`` module attribute that
    is the real function, matched by identity, so no module list needs upkeep.
    ``mcp_coder.workflow_steps.commit`` itself keeps the real functions, so its
    own tests and ``format_best_effort``'s call to ``run_formatters`` stay real.

    The scan only sees modules already loaded when the fixture runs. Every
    current importer (under ``workflows/`` and ``workflow_steps/``) is imported
    at collection time by its own tests, so it is loaded by then.

    Tests marked ``real_formatters`` get the mocks but no patching. A test's
    own patch of ``<module>.run_formatters`` is applied after this one and
    undone first, so it still wins. Tests that need the shared mocks request
    ``formatter_mocks`` by name.

    Uses patch.object rather than monkeypatch, for the reason given in
    _resolvable_formatter.
    """
    from mcp_coder.workflow_steps import commit

    mocks = SimpleNamespace(
        run_formatters=MagicMock(return_value=True),
        format_best_effort=MagicMock(return_value=None),
    )
    if request.node.get_closest_marker("real_formatters") is not None:
        yield mocks
        return
    names = ("run_formatters", "format_best_effort")
    with contextlib.ExitStack() as stack:
        for module in list(sys.modules.values()):
            module_name = getattr(module, "__name__", None)
            if (
                not isinstance(module_name, str)
                or not module_name.startswith("mcp_coder.")
                or module is commit
            ):
                continue
            for name in names:
                if getattr(module, name, None) is getattr(commit, name):
                    stack.enter_context(
                        patch.object(module, name, getattr(mocks, name))
                    )
        yield mocks


@pytest.fixture(autouse=True)
def _isolate_claude_settings(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Generator[None, None, None]:
    """Keep the real user and managed Claude settings out of every test.

    Points ``CLAUDE_CONFIG_DIR`` at an empty tmp dir and the managed settings
    file at a missing path inside it. Tests marked ``claude_cli_integration``
    or ``llm_integration`` are left alone: they spawn the real Claude, whose
    credentials live in the config dir.

    Uses patch() rather than monkeypatch, for the reason given in
    _resolvable_formatter.
    """
    if any(
        request.node.get_closest_marker(name) is not None
        for name in ("claude_cli_integration", "llm_integration")
    ):
        yield
        return
    from mcp_coder.llm import claude_settings

    config_dir = tmp_path_factory.mktemp("claude_config")
    managed = config_dir / "managed" / "managed-settings.json"
    with contextlib.ExitStack() as stack:
        stack.enter_context(
            patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(config_dir)})
        )
        stack.enter_context(
            patch.object(
                claude_settings,
                "MANAGED_SETTINGS_FILES",
                dict.fromkeys(("win32", "darwin", "linux"), managed),
            )
        )
        yield


@pytest.fixture(autouse=True)
def _no_jenkins_build_url() -> Generator[None, None, None]:
    """Remove BUILD_URL so main() never writes the Jenkins log file in tests.

    pytest started inside a Jenkins executor build sees ``BUILD_URL`` and
    ``MCP_CODER_PROJECT_DIR``; every test calling main() would then write a
    detailed log file into the project's ``logs/`` folder.

    Uses patch.dict() rather than monkeypatch, for the reason given in
    _resolvable_formatter.
    """
    with patch.dict(os.environ):
        os.environ.pop("BUILD_URL", None)
        yield


@pytest.fixture(autouse=True)
def isolate_mlflow_artifacts(
    tmp_path: Path,
) -> Generator[None, None, None]:  # noqa: F841 (autouse fixture)
    """Isolate MLflow artifacts to prevent pollution of project root.

    This fixture automatically sets MLflow's tracking URI to a temporary
    directory for all tests, ensuring that no MLflow databases or artifacts
    are created in the project root directory.
    """
    # Set MLflow tracking URI to temp directory for all tests
    original_uri = os.environ.get("MLFLOW_TRACKING_URI")
    mlflow_temp = tmp_path / ".mlflow_test"
    mlflow_temp.mkdir(exist_ok=True)
    os.environ["MLFLOW_TRACKING_URI"] = f"file:///{mlflow_temp}"

    yield  # Run the test

    # Restore original tracking URI
    if original_uri:
        os.environ["MLFLOW_TRACKING_URI"] = original_uri
    else:
        os.environ.pop("MLFLOW_TRACKING_URI", None)


@pytest.fixture(autouse=True)
def cleanup_test_artifacts() -> Generator[None, None, None]:
    """Clean up any test artifacts created during test execution.

    This fixture automatically runs after every test to ensure no test
    artifacts are left behind that could affect other tests.
    """
    yield  # Run the test first

    # After test execution, clean up any artifacts
    test_dir = Path("tests")

    # Only run cleanup if test_dir exists
    if not test_dir.exists():
        return

    # List of patterns that should be cleaned up
    cleanup_patterns = [
        "*.tmp",
        "tmp*",
        "test_*.log",
        "*.temp",
        "temp_*",
    ]

    # Files/directories that should be preserved
    preserve_files = {
        "__init__.py",
        "conftest.py",
        "README.md",
        "__pycache__",
        ".pytest_cache",
    }

    preserve_dirs = {
        "cli",
        "llm_providers",
        "utils",
        "__pycache__",
        ".pytest_cache",
    }

    # Clean up matching patterns in the tests directory
    for pattern in cleanup_patterns:
        for artifact in test_dir.glob(pattern):
            if (
                artifact.name not in preserve_files
                and artifact.name not in preserve_dirs
            ):
                try:
                    if artifact.is_file():
                        artifact.unlink()
                    elif artifact.is_dir():
                        shutil.rmtree(artifact, ignore_errors=True)
                except (OSError, PermissionError):
                    # If we can't delete it, don't fail the test
                    pass

    # Clean up any directories that might have been created during tests
    for item in test_dir.iterdir():
        if (
            item.is_dir()
            and item.name not in preserve_dirs
            and any(marker in item.name.lower() for marker in ["temp", "tmp", "test_"])
        ):
            # Check if it looks like a test artifact directory
            with contextlib.suppress(OSError, PermissionError):
                shutil.rmtree(item, ignore_errors=True)


@pytest.fixture
def temp_log_file(tmp_path: Path) -> Generator[Path, None, None]:
    """Provide a temporary log file path for tests that need to test logging to files.

    This fixture uses pytest's tmp_path for automatic cleanup and provides
    a standardized way for tests to create log files.

    Args:
        tmp_path: pytest's temporary directory fixture

    Yields:
        Path: Path to a temporary log file
    """
    log_file = tmp_path / "test.log"
    yield log_file
    # tmp_path cleanup is automatic


@pytest.fixture
def isolated_temp_dir(tmp_path: Path) -> Generator[Path, None, None]:
    """Provide an isolated temporary directory for tests that need to create files.

    This fixture ensures tests have a clean temporary directory that's
    automatically cleaned up after the test completes.

    Args:
        tmp_path: pytest's temporary directory fixture

    Yields:
        Path: Path to a temporary directory
    """
    yield tmp_path
    # tmp_path cleanup is automatic


@pytest.fixture(scope="session")
def session_temp_dir() -> Generator[Path, None, None]:
    """Provide a session-scoped temporary directory for expensive setup operations.

    This fixture creates a temporary directory that persists for the entire
    test session, useful for expensive setup operations that can be shared
    across multiple tests.

    Yields:
        Path: Path to a session-scoped temporary directory
    """
    with tempfile.TemporaryDirectory(prefix="pytest_session_") as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def require_claude_cli() -> None:
    """Skip test if Claude CLI is not installed.

    This fixture checks if Claude Code CLI is available on the system.
    Tests that require actual Claude CLI executable should use this fixture.

    Usage:
        @pytest.mark.claude_cli_integration
        def test_something(require_claude_cli):
            # Test code that needs Claude CLI
            pass

    Raises:
        pytest.skip: When Claude CLI is not found on the system
    """
    from mcp_coder.llm.providers.claude.claude_executable_finder import (
        find_claude_executable,
    )

    try:
        find_claude_executable()
    except FileNotFoundError as e:
        pytest.skip(
            f"Claude CLI not installed: {e}\n"
            "Install with: npm install -g @anthropic-ai/claude-code"
        )


@pytest.fixture
def require_copilot_cli() -> None:
    """Skip test if Copilot CLI is not installed."""
    from mcp_coder.utils.executable_finder import find_executable

    try:
        find_executable("copilot", install_hint="")
    except FileNotFoundError:
        pytest.skip("Copilot CLI not installed")
