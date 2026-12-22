# Step 6 — Hub raw readers and the bot-category pair

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The hub's last raw readers use the model, the `/approve` promotions list comes from the
model, and the `{"bot_pickup", "bot_busy"}` pair is defined once.

## WHERE

- `config/label_config.py` — add `BOT_CATEGORIES`, the `Promotion` alias and `LabelCatalogue.promotions()`.
- `hub/core/actions/labels.py` — **deleted** (`workflow_label_names`). Its users:
  `hub/core/app.py:230`, `hub/core/actions/hand_to_bot.py:130`, `hub/core/actions/merge.py:171`.
- `hub/core/sources/pr_health.py:299` — `names = build_label_lookups(...)["id_to_name"]`.
- `hub/core/cycles/launch_bot_records.py:112-114` — promotions for park records.
- Pair copies: `hub/core/assess/whose_turn.py:53` (`_KEEP_WATCHING`), `hub/core/watch/epic.py:30`
  (`_MEMBER_CATEGORIES`), `hub/core/watch/epic_run.py:31` (`_BOT_CATEGORIES`), `hub/core/filters.py:175`.

## WHAT

```python
BOT_CATEGORIES: frozenset[Category] = frozenset({"bot_pickup", "bot_busy"})
"""Categories where the bots own the issue."""

Promotion = tuple[str, str, str | None]  # (current, promotes_to, promotes_to_when_blocked)

class LabelCatalogue:
    def promotions(self) -> tuple[Promotion, ...]:
        """Every workflow label with promotes_to, in file order."""
```

## HOW

- `app.py`, `hand_to_bot.py`, `merge.py`: `load_label_catalogue().by_id("<id>").name` where they
  indexed `workflow_label_names()[...]`; `merge.py` binds `labels = load_label_catalogue()` once.
- `sources/pr_health.py`: `labels = load_label_catalogue()`; `labels.by_id(x).name` instead of `names[x]`.
- `launch_bot_records.py`: delete the local `Promotion` alias (import it from config);
  `_apply_records` binds `promotions = load_label_catalogue().promotions()` only when a park record
  exists (keep the `any(record.kind == "park" ...)` guard: the model is cached, the guard just avoids
  work); `_label_pair` takes `Sequence[Promotion]`. A `ValueError` from the builder is caught where
  `launch_bot` already catches the cycle's errors (accepted change: today the `KeyError` escapes).
- Replace the three local frozensets and the `filters.py` tuple with `BOT_CATEGORIES`.
  Keep `epic_run`'s `info.internal_id == "pr_created"` and the others' `info.bots_follow_up` as they are —
  they are different questions.
- Remove now-unused raw imports (`build_label_lookups`, `get_promotions`, `load_labels_config`,
  `get_labels_config_path`) from these modules.

## ALGORITHM

```
promotions(): return tuple((s.name, s.promotes_to, s.promotes_to_when_blocked)
                           for s in self.statuses.values() if s.promotes_to is not None)
```

## DATA

`BOT_CATEGORIES: frozenset[Category]`; promotions as `tuple[Promotion, ...]` in file order —
the same shape `get_promotions` returns today (it stays for park and define-labels until steps 7 / 10).

## TESTS

- `tests/hub/core/actions/test_labels.py` — **deleted** with the module; its assertion
  (`pr_created` id maps to `status-10:pr-created`) moves to `tests/config/test_label_catalogue.py`
  as a `by_id` case on the shipped catalogue.
- `tests/hub/core/cycles/test_launch_bot_records.py`: drop `LABELS_PATH`, `LabelsConfig` and the load-count
  assertions; the `labels_config` fixture patches `launch_bot_records.load_label_catalogue` with
  `lambda: catalogue_from_config(data)` where `data` is `minimal_labels_config()` plus the test's
  promotions (all entries valid). Keep the behavioural cases (park swap, no park record).
- `tests/hub/core/actions/test_hand_to_bot.py`, `test_merge.py`, `test_update_branch.py`,
  `tests/hub/core/test_app_watch.py`, `tests/hub/ui/test_merge_ui.py`: patches of
  `workflow_label_names` / the raw loader become patches of `load_label_catalogue` in the consuming module
  (or none when the shipped labels suffice).
- `tests/hub/core/sources/` tests of `pr_health` that patch the raw loader.
- `tests/config/test_label_catalogue.py`: `BOT_CATEGORIES == {"bot_pickup", "bot_busy"}`;
  `promotions()` order and a `None` blocked target; equal to `get_promotions` on the shipped file
  (this comparison is replaced by expected tuples in step 10, which deletes `get_promotions`).
- Slow / integration tests: none.
