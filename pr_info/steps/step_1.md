# Step 1 — Messages about config.toml show no file content

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 only, tests
> first. Then run the project's checks and fix what they report.

## WHERE

- `src/mcp_coder/config/toml_utils.py`
- `src/mcp_coder/utils/user_config.py`

## WHAT

```python
# toml_utils.py
def toml_error_line(error: tomllib.TOMLDecodeError) -> int | None: ...
def format_toml_error(
    file_path: Path, error: tomllib.TOMLDecodeError, *, show_content: bool = True
) -> str: ...

# user_config.py
class UserConfigError(ValueError):
    def __init__(self, path: Path, line: int | None, message: str) -> None: ...
    # attributes: path, line; str(exc) is the message
```

## HOW

- `show_content=True` (default) keeps today's output byte for byte; `load_toml` is not changed.
- `load_config()` passes `show_content=False` and raises `UserConfigError` for every failure,
  always `from None`.
- `get_config_values()` and `_verify_section()`: delete the `('{value}')` part of the wrong-type
  messages. Section, key, expected and actual type stay.
- Never log or print attributes of the original exception.

## ALGORITHM

`toml_error_line`: match `\(at line (\d+), column \d+\)$` against `str(error)`; `None` at end of
document. Anchor it at the end: a quoted key name can itself contain "at line 9". Do not use
`lineno` / `colno`.

`format_toml_error(show_content=False)`:

```
header = '  File "<path>", line N'      # without ", line N" when N is None
no line content, no "^"
reason = cut the quoted name out of str(error)
append "TOML parse error: <reason>"
hints as today; the curly-quote check may read the line, never prints it
  (tolerate OSError and UnicodeDecodeError while reading)
```

Cutting names: one pattern for the four messages that quote them — `Cannot declare`,
`Cannot mutate immutable namespace`, `Cannot redefine namespace`, `Duplicate inline table key`:

```
^(<prefixes>) .*?(?P<tail>(?: twice)? \((?:at line \d+, column \d+|at end of document)\))$
-> \1\g<tail>, then "Cannot declare twice" -> "Cannot declare a table twice"
```

`load_config`, in this order:

```
TOMLDecodeError     -> (path, toml_error_line(e), format_toml_error(..., show_content=False))
UnicodeDecodeError  -> line = e.object[:e.start].count(b"\n") + 1
                       message: '  File "<path>", line N' + "TOML parse error: not valid UTF-8"
(OSError, ValueError) -> (path, None, "Error reading config file: <path>\n<e>")
```

## DATA

`UserConfigError.line`: 1-based line, or `None` (file can't be opened, error at end of document).

## TESTS

Write first. Use a made-up secret such as `sk-made-up-secret-123`.

- `tests/config/test_toml_utils.py`: `show_content=False` has no line content and no `^`; no
  `line None` at end of document ("at end of document" is present); both hints still appear.
  Existing tests stay unchanged.
- `tests/utils/test_user_config.py`:
  - Reverse `test_load_config_raises_with_detailed_error_on_invalid_toml`: path, line and
    `TOML parse error` present, line content absent.
  - Parametrize broken files with the secret as: unclosed value; table declared twice; duplicate
    inline-table key; redefined namespace; mutated inline table. The secret is absent from
    `str(exc)` and from `"".join(traceback.format_exception(exc))`, also via
    `get_config_values()`. Assert `exc.line`.
  - Not UTF-8: file name, line, "not valid UTF-8", `TOML parse error`.
  - Config path is a directory: `UserConfigError` with `line is None`.
- `tests/utils/test_user_config_schema.py`: wrong-type secret value is not in the
  `get_config_values()` message.
- `tests/utils/test_verify_config.py`: the secret is in no entry for a broken file and for a
  value of the wrong type.

Slow or integration tests: none.
