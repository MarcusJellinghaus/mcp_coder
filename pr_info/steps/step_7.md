# Step 7 — `current_status` with an optional read time

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Existing callers and the existing `test_current_status` cases must stay
> unchanged. Write the tests first, then the code. Run all checks (including
> lint-imports, tach, vulture and the file-size check), then make exactly
> one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/console_log.py`: `current_status`
- `tests/jenkins_operations/test_console_log.py`

## WHAT

```python
def current_status(
    log_label: str | None,
    log_end: datetime | None,
    read: IssueRead | None,
    read_at: datetime | None = None,
) -> list[str] | None: ...
```

Docstring addition:
- `read_at`: when the issue was read (F2's `issue_read_at`); None when unknown.
- A read taken after the build ended already holds the build's label change,
  so it wins.
- `read_at` must be the caller's own read time, not the issue cache's
  `last_checked`.

## HOW

- Keyword parameter with default `None`. No caller changes (`watch.py`
  keeps passing three arguments).

## ALGORITHM

```
if read is None: return [log_label] if log_label else None
if log_label is None or log_end is None: return status_labels(read.names)
newer = read.updated_at is not None and read.updated_at > log_end
read_after = read_at is not None and read_at > log_end
return status_labels(read.names) if newer or read_after else [log_label]
```

## DATA

`list[str] | None`, unchanged.

## Tests (write first)

New parametrized `test_current_status_with_read_time`, reusing `NOW`,
`LOG`, `READ` and `_read` in `test_console_log.py`:

| log_label | log_end | read | read_at | expected |
|---|---|---|---|---|
| `LOG` | `NOW` | `_read(NOW - 1 s)` | `NOW + 1 s` | `READ` |
| `LOG` | `NOW` | `_read(NOW - 1 s)` | `NOW - 1 s` | `[LOG]` |
| `LOG` | `NOW` | `_read(NOW - 1 s)` | `NOW` | `[LOG]` |
| `LOG` | `NOW` | `_read(None)` | `NOW + 1 s` | `READ` |
| `LOG` | `NOW` | `_read(NOW + 1 s)` | `None` | `READ` |
| `LOG` | `NOW` | `None` | `NOW + 1 s` | `[LOG]` |
| `None` | `NOW` | `_read(NOW - 1 s)` | `NOW - 1 s` | `READ` |

The existing `test_current_status` stays as is: it calls without `read_at`.

## Commit

`feat(jenkins): let current_status take the issue read time`
