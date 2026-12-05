# Step 4 — Strict sessions loader

## LLM prompt

> Read `pr_info/steps/summary.md` and issue #1564, then implement **Step 4** as described in `pr_info/steps/step_4.md`. Write the tests in `tests/workflows/vscodeclaude/test_sessions.py` first, then add `load_sessions_strict`. `load_sessions` keeps its behaviour. Run all checks. One commit.

## Goal

The hub's `sessions` source must tell "no sessions" apart from "could not read the file". `save_sessions` writes non-atomically, so a read during a CLI write can fail.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/sessions.py`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py`: export `load_sessions_strict`
- `tests/workflows/vscodeclaude/test_sessions.py`: new test class

## WHAT

```python
def _store_with_defaults(data: dict[str, Any]) -> VSCodeClaudeSessionStore:
    """Fill the store and per-session field defaults (shared by both loaders)."""

def load_sessions_strict() -> VSCodeClaudeSessionStore:
    """Load sessions like load_sessions, but raise on a read or parse error.

    A missing file still means no sessions.

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If the file is not valid JSON (e.g. truncated).
    """
```

## HOW / ALGORITHM

```
_store_with_defaults: today's "Validate structure" block (sessions / last_updated / per-session setdefault) -> cast(...)
load_sessions:        missing -> empty store; try: return _store_with_defaults(json.loads(read_text())) except (JSONDecodeError, OSError): warn; empty  (unchanged behaviour)
load_sessions_strict: missing -> empty store; return _store_with_defaults(json.loads(sessions_file.read_text(encoding="utf-8")))
```

## Tests (write first)

Patch `mcp_coder.workflows.vscodeclaude.sessions.get_sessions_file_path` to a `tmp_path` file, as the existing tests in `test_sessions.py` do.

- Missing file → `{"sessions": [], "last_updated": ""}`.
- Truncated JSON (`'{"sessions": ['`) → raises `json.JSONDecodeError`.
- Unreadable file: patch `Path.read_text` to raise `OSError` → raises `OSError`.
- A valid file with a session lacking `last_active` → the defaults are filled in (`None`), the same as `load_sessions`.
- `load_sessions` with truncated JSON still returns an empty store. This is already covered; keep it.

## DATA

`VSCodeClaudeSessionStore`.
