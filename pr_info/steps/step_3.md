# Step 3 — Diagnostics: link data, issue keys as text

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) of
issue #1848. Steps 1 and 2 are done. Write the tests first, then the code. Keep it minimal
(KISS). One commit: tests + implementation + docs, all checks passing.

## WHERE

- Modify `src/mcp_coder/hub/core/diagnostics.py` (`to_jsonable`, `_links`)
- Modify `tests/hub/core/test_diagnostics.py`
- Modify `docs/hub/data-model.md` (diagnostics export paragraph)

## WHAT

```python
def to_jsonable(obj: object) -> Any   # new branch: issue-key tuple -> key_text
def _links(snapshot: HubSnapshot) -> dict[str, object]   # adds components, headers, members
```

## HOW

- `to_jsonable`: after the NamedTuple branch (NamedTuples keep their `_asdict` form) and before
  the generic list/tuple branch: `if _is_issue_key(obj): return key_text(obj)`. Docstring: issue
  keys become `owner/repo#N`, in values as in mapping keys, so group-tree keys, `components`
  and `headers` share one spelling.
- `_links` reads only `parent`, `sub_issues`, `blocked_by` from `snapshot.issues`, one field at a
  time — never the whole `IssueData` (bodies; same reason as `VALUE_FACTS`). Uses `.get`, so an
  absent field is `None` (not fetched) and `[]` stays `[]`.
- Docstring of `_links`: what `members` covers (every member of each work group that holds a shown
  row) and that both edge sides are exported (a parent's `sub_issues`, a child's `parent`).
- `docs/hub/data-model.md`: links carry `components`, `headers` and per-member raw link fields for
  the groups of shown rows; issue keys everywhere as `owner/repo#N`.

## ALGORITHM — `_links`

```
links = snapshot.links
members_of = {}                                       # group key -> [member keys]
for key, group in links.components.items(): members_of.setdefault(group, []).append(key)
shown = {links.components[r.key] for r in snapshot.rows if r.key in links.components}
members = {key: {"is_parent": key in links.is_parent, "parent": issue.get("parent"),
                 "sub_issues": issue.get("sub_issues"), "blocked_by": issue.get("blocked_by")}
           for group in shown for key in members_of[group] if (issue := snapshot.issues.get(key)) is not None}
return {counts, open_blockers, epic_progress (unchanged), "components": members_of,
        "headers": links.headers, "members": members, "groups": snapshot.groups}
```

Iterate `shown` in sorted order so the output is stable.

## DATA

```json
"components": {"owner/repo#3": ["owner/repo#1", "owner/repo#2", "owner/repo#3"]},
"headers": {"owner/repo#3": "owner/repo#3"},
"members": {"owner/repo#1": {"is_parent": false, "parent": {"repo": "owner/repo", "number": 3},
                             "sub_issues": null, "blocked_by": []}, ...},
"groups": [{"key": "owner/repo#3", "row": "owner/repo#3", "children": [...], ...}]
```

## TESTS first — `tests/hub/core/test_diagnostics.py`

- `test_nested_row_becomes_key_text`: `result["key"] == "o/r#7"`.
- `test_frozenset_sorts_mixed_items`: the `("x", 2)` item becomes `"x#2"`.
- New `test_issue_key_tuple_becomes_text`: `to_jsonable([("o/r", 5)]) == ["o/r#5"]`;
  `to_jsonable(("o/r", True))` is not converted (bool is not an issue number);
  a NamedTuple with `(str, int)` fields stays a dict.
- `test_build_links` (extend): issues built with `make_linked_issue` (`tests/hub/builders.py`):
  epic `owner/repo#3` with `sub_issues=[make_ref(..., 1)]`; `#2` with `parent=#3`, no
  `sub_issues` ref on #3 for it (edge from the child side only), `blocked_by=[]`; `#1` without
  `blocked_by` (absent); a separate group `#9` with no shown row. `LinkIndex(components=…,
  headers=…, is_parent=frozenset({#3}), …)` set by hand; rows for `#1` only. Assert:
  - `components` maps `"owner/repo#3"` to the three members and holds `#9`'s group too;
  - `headers["owner/repo#3"] == "owner/repo#3"`;
  - `members` has `#1`, `#2`, `#3`, not `#9`; `#3["is_parent"] is True`; `#3["sub_issues"]`
    lists the `#1` ref; `#2["parent"] == {"repo": "owner/repo", "number": 3}`;
    `#1["blocked_by"] is None`, `#2["blocked_by"] == []`;
  - `groups[0]["key"]` is one of the `components` keys' spelling (`"owner/repo#1"` for the leaf).
- New `test_build_links_never_exports_issue_bodies`: issue body set to `MARKER` → `MARKER` not in
  the text.
