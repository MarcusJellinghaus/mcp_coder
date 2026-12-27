# Summary: record tool result size and format (interactive source) — #2026

## Goal

`extract_permission_events.py --source interactive` reports how large each tool
result is and which format it has, so it is visible which tools fill Claude's
context. Two new event fields go into JSONL and CSV; the interactive summary gets
a per-tool size table and a per-format count line.

## Architectural / design changes

- **No new script, no new module.** The interactive source
  (`tools/mlflow/_source_transcripts.py`) is extended in place.
- **Measurement on raw content.** A new pure helper `result_size(content)` in
  `_source_transcripts.py` measures the raw `tool_result.content` inside
  `index_transcript`. `result_text` is not used for this: it loses block types and
  appends the text form of non-text blocks. `result_text` and everything that
  reads it (`user_reply`, rejection detection, follow-up analysis) stay unchanged.
- **Result map gets two keys.** Each entry of the result map from
  `index_transcript` gains `chars` and `format` next to `is_error`, `text`,
  `interrupted`.
- **Event schema gets two fields.** `result_chars` (int or `None`) and
  `result_format` (str or `None`). `None` only when no result block arrived.
- **Shared CSV schema.** `CSV_COLUMNS` in `_permission_common.py` gets both column
  names. The headless source is not changed: `write_outputs` already writes
  missing keys as empty cells (`restval=""`).
- **Summary.** `print_summary_interactive` calls a new `_print_result_sizes`
  helper. The percentile rule is a local three-line copy of `pct` from
  `tools/workflow_timing/analyze_llm_timing.py` (separate script folder, no import).

### Field rules

| `content` | `result_chars` | `result_format` |
|---|---|---|
| string (also `""`) | `len(content)` | `string` |
| non-empty list | summed length of string `text` of `text` blocks; other blocks 0 | `list:` + sorted distinct block types, comma-separated; a block without a string `type` is `unknown` |
| missing, `None`, `[]` | 0 | `empty` |
| any other shape | 0 | `other` |
| no result block | `None` | `None` |

## Files

Modified:

- `tools/mlflow/_source_transcripts.py` — `result_size`, `_pct`, `_print_result_sizes`;
  `index_transcript`, `extract_session_events`, `print_summary_interactive` extended.
- `tools/mlflow/_permission_common.py` — `CSV_COLUMNS` gets `result_chars`, `result_format`.
- `tools/mlflow/README.md` — "Analysing interactive sessions" lists both fields.
- `tests/tools/mlflow/test_extract_permission_events.py` — new tests.

Created: none (besides these plan files).

## Steps

1. `step_1.md` — size/format measurement, event + CSV fields, summary table,
   README, tests (one commit).
