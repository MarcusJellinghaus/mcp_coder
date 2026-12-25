"""Tree expansion: every parent node expanded, except those the user collapsed.

``TreeExpansion`` holds the set of collapsed nodes, keyed by
``HubTreeModel.expansion_key``. On every model ``layoutChanged`` (an applied
snapshot that changes the tree's structure or order, and every sort) it
expands each parent node whose key is not in the set; a node the user
collapsed stays collapsed, also after it disappears and comes back. The
``expanded`` / ``collapsed`` signals of the view keep the set current, so an
arrow click and the ancestors ``scrollTo`` opens are both remembered.

No guard is needed while expanding: only nodes whose key is not in the set
are expanded, so the ``expanded`` handler's removal changes nothing for them.
The save callback runs only when the set really changed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence, Set
from functools import partial
from typing import Any

from PySide6.QtCore import QModelIndex
from PySide6.QtWidgets import QTreeView

from ..core.model import GroupKey, GroupNode, HubSnapshot
from .persistence import load_collapsed
from .tree_model import HubTreeModel

__all__ = ["TreeExpansion", "prune_collapsed"]


def _parent_keys(nodes: Sequence[GroupNode]) -> Iterator[GroupKey]:
    """Yield the key of every node with children, at any depth."""
    for node in nodes:
        if node.children:
            yield node.key
            yield from _parent_keys(node.children)


def prune_collapsed(keys: Set[GroupKey], snapshot: HubSnapshot) -> set[GroupKey]:
    """Return ``keys`` without entries of closed or missing issues in trusted repos.

    A key whose node is still in the tree is always kept: a closed epic's
    group is a label-only node keyed by the closed issue. A repo is trusted
    when it has scope rows, was fetched and has no error; only then does a
    missing or closed issue mean the node is gone for good. Sentinel keys
    never match a repo of the scope rows, so they are kept.
    """
    names = {row.key[0]: row.repo_name for row in snapshot.scope_rows}
    in_tree = set(_parent_keys(snapshot.groups))
    kept: set[GroupKey] = set()
    for key in keys:
        if key in in_tree:
            kept.add(key)
            continue
        name = names.get(key[0])
        state = snapshot.repos.get(name) if name is not None else None
        trusted = (
            state is not None and state.last_fetched is not None and not state.error
        )
        issue = snapshot.issues.get(key)
        if trusted and (issue is None or issue["state"] != "open"):
            continue
        kept.add(key)
    return kept


class TreeExpansion:
    """Expands every parent node except those the user collapsed; remembers those.

    ``collapsed`` is loaded from ``saved`` (the ``COLLAPSED_KEY`` value);
    ``on_change`` runs whenever the set changes, to schedule a save.
    """

    def __init__(
        self,
        tree: QTreeView,
        model: HubTreeModel,
        saved: Any,
        on_change: Callable[[], None],
    ) -> None:
        self._tree = tree
        self._model = model
        self._on_change = on_change
        self.collapsed: set[GroupKey] = load_collapsed(saved)
        # pylint: disable-next=no-member  # inherited Qt signal
        model.layoutChanged.connect(self._on_layout)
        # pylint: disable-next=no-member  # inherited Qt signal
        tree.expanded.connect(partial(self._on_toggle, collapsed=False))
        # pylint: disable-next=no-member  # inherited Qt signal
        tree.collapsed.connect(partial(self._on_toggle, collapsed=True))

    def clear(self) -> None:
        """Forget every collapse; the next ``layoutChanged`` expands all nodes."""
        self.collapsed.clear()

    def _on_layout(self, *_args: Any) -> None:
        """Drop stale keys, then expand every parent node not in the set."""
        snapshot = self._model.snapshot
        if snapshot is not None:
            kept = prune_collapsed(self.collapsed, snapshot)
            if kept != self.collapsed:
                self.collapsed = kept
                self._on_change()
        for key, index in self._model.parent_nodes():
            if key not in self.collapsed and not self._tree.isExpanded(index):
                self._tree.expand(index)

    def _on_toggle(self, index: QModelIndex, *, collapsed: bool) -> None:
        """Record a collapse or expansion of the node at ``index``."""
        key = self._model.expansion_key(index)
        if key is None:
            return
        before = len(self.collapsed)
        if collapsed:
            self.collapsed.add(key)
        else:
            self.collapsed.discard(key)
        if len(self.collapsed) != before:
            self._on_change()
