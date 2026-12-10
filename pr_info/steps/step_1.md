# Step 1 — Durable write and a last-good backup on every write

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_1.md`) for issue #1723. TDD: write / rewrite the tests
> listed below first, then change `src/mcp_coder/hub/core/settings.py` until
> they pass. Do not touch the load side beyond what is stated here (recovery
> from `.bak` is step 2). Run the quality checks, then format and commit once.

## WHERE

- `src/mcp_coder/hub/core/settings.py`
- `tests/hub/core/test_settings.py`
- `tests/hub/core/test_settings_writer.py`
- `docs/hub/data-model.md` (§5.1 `hub.json` row only)

## WHAT

New / changed module-level functions in `settings.py`:

```python
def _read_object(path: Path) -> tuple[dict[str, Any] | None, str | None]: ...
def _write_durable(path: Path, text: str) -> bool: ...
def _copy_corrupt(path: Path) -> None: ...
def _write_file(path: Path, text: str) -> None:   # was (path, text, backup_corrupt)
```

`SettingsStore`: remove the `_corrupt` attribute; `_save` and `_run` call
`_write_file(self._path, text)`. `_load` uses `_read_object` for `hub.json`
(still returns `{}` and logs its existing WARNING on an unreadable file — step 2
changes that).

## HOW

- New imports: `shutil`. Reuse `_REPLACE_RETRY_DELAY` for the read retry.
- Backup path: `path.with_name(path.name + ".bak")`.
- Corrupt copy: `path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")`
  via `shutil.copy2`; an `OSError` logs one WARNING and the write continues.
- Text mode with `encoding="utf-8"` kept (same bytes as today). No directory fsync.
- Update the module docstring ("atomic writes and corrupt-file fallback" →
  durable writes, last-good `.bak`, `.corrupt-<ts>` copies).

## ALGORITHM

```text
_read_object(path):
    if not path.exists(): return None, None                       # missing
    read text (PermissionError → sleep _REPLACE_RETRY_DELAY, read once more)
    OSError / ValueError → return None, str(exc)
    not a dict → return None, "not a JSON object"; else return data, None

_write_durable(path, text):
    tmp = <name>.<uuid>.tmp; mkdir parent; open(tmp, "w", utf-8): write, flush, os.fsync(fileno)
    OSError → warn "Could not write hub settings", unlink tmp, return False
    os.replace(tmp, path); PermissionError → sleep, retry once; still failing → warn
        "Could not save hub settings", unlink tmp, return False
    return True

_write_file(path, text):
    data, error = _read_object(path)
    if data is not None: _write_durable(bak, json.dumps(data, indent=2))
    elif error is not None: _copy_corrupt(path)
    _write_durable(path, text)
```

## DATA

- `_read_object` → `(dict, None)` readable object; `(None, None)` missing;
  `(None, "<error text>")` unreadable (includes zero-byte and all-NUL files).
- `_write_durable` → `True` when `path` now holds `text`.
- Files: `hub.json`, `hub.json.bak` (last readable `hub.json` before the latest
  write), `hub.json.corrupt-<YYYYmmdd-HHMMSS>` (copy of an unreadable `hub.json`).

## Tests (write first)

`tests/hub/core/test_settings.py`:

- `test_durable_write_fsyncs_before_replace`: patch `os.fsync` and `os.replace`
  (wrapping the real ones) to append to one call list; with an existing valid
  `hub.json`, one `update` → order `fsync, replace` (`.bak`), `fsync, replace`
  (`hub.json`); the replace targets are `hub.json.bak` then `hub.json`.
- `test_readable_file_becomes_backup_on_write`: valid `hub.json` with
  `{"view_mode": "all"}` → `update` → `.bak` parses to the old data, `hub.json`
  to the new.
- Replace `test_corrupt_file_falls_back_and_is_backed_up` with
  `test_corrupt_file_is_copied_and_good_backup_kept`: `hub.json` = `b"{not json"`,
  `.bak` = valid object → store gives defaults (unchanged behaviour for now) →
  `update` → exactly one `hub.json.corrupt-*` with the corrupt bytes, `.bak`
  unchanged, `hub.json` holds the new data. Also assert: `hub.json` exists after
  the load; `hub.json` still exists after the `update`; the corrupt file was
  copied, not moved (the original `hub.json` path still exists next to the
  `hub.json.corrupt-*` copy).
- Replace `test_non_object_file_counts_as_corrupt`: `[1, 2]` → after `update`
  copied to `hub.json.corrupt-*`, no `.bak` created.
- Parametrised `test_read_object` for: missing, zero-byte, all-NUL
  (`b"\x00" * 857`), `"[1, 2]"`, `"{not json"`, valid object.
- `test_read_object_retries_once_on_permission_error`: patch `Path.read_text`
  to raise `PermissionError` once, `_REPLACE_RETRY_DELAY` = 0 → data returned;
  raising twice → `(None, <error>)`.
- Keep `test_replace_fails_twice_keeps_memory` (no `hub.json` yet, so no `.bak`
  replace); add a variant with an existing valid `hub.json`: both replaces fail
  → memory kept, `hub.json` unchanged, no `*.tmp` left.

`tests/hub/core/test_settings_writer.py`:

- `slow_write` / `broken_write` fakes take `(path, text)`.
- Rewrite `test_corrupt_file_is_backed_up_on_the_first_write` as
  `test_corrupt_file_is_copied_on_the_first_write`: after the first write one
  `hub.json.corrupt-*` holds `{not json`; after a second write `hub.json.bak`
  holds the first written state and still only one `.corrupt-*` exists.

## Docs

`docs/hub/data-model.md` §5.1, `hub.json` row, "Conflict handling":
`atomic write.` → `durable write (temp file + fsync + os.replace); the last
readable hub.json is kept as hub.json.bak, an unreadable one is copied to
hub.json.corrupt-<YYYYmmdd-HHMMSS>.`

## Quality checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit-marker filter from
  `.claude/CLAUDE.md` and `extra_args=["tests/hub/core/test_settings.py", "tests/hub/core/test_settings_writer.py"]`
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then one commit:
  `fix(hub): fsync hub.json writes and keep a last-good backup`
