# Step 1 — langchain helper, unit tests, `test_langchain_configured`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> TDD: write the unit tests in `tests/test_external_config_checks.py` first, then the helper in
> `tests/external_config_checks.py`, then rewire `_require_langchain_config` and add
> `test_langchain_configured`, then add the exception line to `.claude/knowledge_base/python.md`.
> Run the project's checks, then commit once.

## WHERE

- Create `tests/external_config_checks.py` (module docstring: helpers that list missing
  configuration of the external test groups; used by the skip helpers and by one failing
  check test per group). **No `pytestmark`.**
- Create `tests/test_external_config_checks.py` (no marker).
- Modify `tests/llm/providers/langchain/test_langchain_integration.py`.
- Modify `.claude/knowledge_base/python.md`, bullet "**Tests for optional resources should
  skip, not fake.**": append one sentence (or one sub-bullet directly under it), e.g.

  ```markdown
    Exception: each external test group has one credential check test
    (`test_<group>_configured`) that fails instead of skipping, naming what is missing, so a
    scheduled run of the group cannot pass by skipping everything.
  ```

  Keep it to one sentence; do not touch other rules.

## WHAT

```python
# tests/external_config_checks.py
REPO_DIR: Path = Path(__file__).resolve().parents[1]

def _installed(name: str) -> bool: ...
def _missing_langchain_credentials() -> list[str]: ...
def missing_langchain_config() -> list[str]: ...
```

```python
# tests/llm/providers/langchain/test_langchain_integration.py
def _require_langchain_config() -> None: ...          # now skips on helper output
def test_langchain_configured() -> None: ...          # module pytestmark = langchain_integration
```

## HOW

- `external_config_checks.py` imports `_load_langchain_config` from
  `mcp_coder.llm.providers.langchain._config_source` at module level (as the test file does).
- `_require_langchain_config()`:
  `missing = _missing_langchain_credentials(); if missing: pytest.skip("; ".join(missing))`.
  Drop its now-unused imports (`importlib.util`, possibly `os`) if nothing else in the file
  uses them.
- `test_langchain_configured` is a module-level function in `test_langchain_integration.py`;
  the module's `pytestmark` gives it `langchain_integration`, so `_tmp_home` does not redirect
  `Path.home()`.
- `_find_mcp_workspace` and `TestMcpServerIntegration._find_mcp_config` stay unchanged.

## ALGORITHM

```
_installed(name): try find_spec(name) is not None; except (ImportError, ValueError): False
_missing_langchain_credentials():
    if not _installed("langchain_core"): return ["langchain-core not installed"]
    try cfg = _load_langchain_config()
    except Exception as exc: return [f"Could not load langchain config: {exc}"]
    missing = []
    if no cfg["backend"]: append "llm.langchain.backend not set in config.toml"
    if no cfg["model"]:   append "llm.langchain.model not set in config.toml"
    backend in {openai: OPENAI_API_KEY, gemini: GEMINI_API_KEY, anthropic: ANTHROPIC_API_KEY}
        and neither env var nor cfg["api_key"] → append "No <Name> credentials: set <VAR> or [llm.langchain] api_key"
missing_langchain_config():
    missing = _missing_langchain_credentials()
    + "<pkg> not installed" for pkg in ("langchain_mcp_adapters", "mcp", "langgraph") if not _installed(pkg)
    + "mcp-workspace not installed in venv" if neither mcp-workspace.exe nor mcp-workspace in Path(sys.executable).parent
    + "No .mcp.json found" if neither REPO_DIR/.mcp.json nor Path.cwd()/.mcp.json is a file
```

Keep the skip messages' wording equal to today's skips (same texts as listed above).

## DATA

`list[str]`; empty = configured. Check test:

```python
def test_langchain_configured() -> None:
    """Fails, naming what is missing, when the langchain group is not configured."""
    missing = missing_langchain_config()
    assert not missing, "langchain not configured: " + "; ".join(missing)
```

## Tests (`tests/test_external_config_checks.py`)

Patch `external_config_checks._installed`, `external_config_checks._load_langchain_config`,
env vars (`monkeypatch.setenv/delenv`), `sys.executable` / `REPO_DIR` / `Path.cwd` via
`monkeypatch` with `tmp_path`.

- `_installed`: real installed module (`"pytest"`) → True; unknown name → False;
  `find_spec` raising `ValueError` (patch `importlib.util.find_spec`) → False.
- credentials: langchain-core missing → single entry; `_load_langchain_config` raises
  `RuntimeError("bad toml")` → `["Could not load langchain config: bad toml"]`;
  backend / model missing → both named;
  per backend (parametrize openai/gemini/anthropic) no env + no api_key → named; env var set →
  `[]`; `api_key` in config → `[]`.
- `missing_langchain_config`: everything present (fake venv dir with `mcp-workspace` file,
  `.mcp.json` in fake repo dir) → `[]`; each package missing → named; no mcp-workspace →
  named; no `.mcp.json` → named.
