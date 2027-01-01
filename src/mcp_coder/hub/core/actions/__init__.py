"""Registered actions (``ACTIONS``); types live in ``base``."""

from __future__ import annotations

from .assign import ASSIGN_ME, UNASSIGN_ME
from .base import Action
from .comments_handled import MARK_COMMENTS_HANDLED
from .dependabot import ASK_DEPENDABOT_REBASE, ASK_DEPENDABOT_RECREATE
from .dependency_chart import DEPENDENCY_CHART
from .extra_labels import EXTRA_LABELS_DIALOG
from .favourites import ADD_FAVOURITE, ADD_FAVOURITE_DIALOG, REMOVE_FAVOURITE
from .hand_to_bot import HAND_TO_BOT_CI, HAND_TO_BOT_CONFLICT, START_REVIEW_FOLLOW_UP
from .issue_history import HISTORY
from .kept_merged import CLEAR_MERGED, DISMISS_MERGED
from .menu import CONFIG_ERROR, OPEN_CONFIG, REPOS, RUN_VERIFY
from .merge import MERGE, MERGE_PR
from .open_console import OPEN_CONSOLE
from .open_issue import OPEN_ISSUE
from .open_pr import OPEN_CI_RUN, OPEN_PR
from .refresh_issue import REFRESH_ISSUE, REFRESH_PR
from .repo_extras import OPEN_REPO_SESSION, VERIFY_REPO
from .security_alerts import SECURITY_ALERTS_DIALOG
from .sessions import (
    DELETE_SESSION_FOLDER,
    OPEN_SESSION,
    REOPEN_SESSION,
    SHOW_SESSION,
)
from .update_branch import UPDATE_BRANCH

ACTIONS: list[Action] = [
    CLEAR_MERGED,
    REPOS,
    OPEN_CONFIG,
    RUN_VERIFY,
    CONFIG_ERROR,
    ADD_FAVOURITE_DIALOG,
    EXTRA_LABELS_DIALOG,
    SECURITY_ALERTS_DIALOG,
    MERGE,
    HAND_TO_BOT_CONFLICT,
    HAND_TO_BOT_CI,
    START_REVIEW_FOLLOW_UP,
    UPDATE_BRANCH,
    MERGE_PR,
    ASK_DEPENDABOT_REBASE,
    ASK_DEPENDABOT_RECREATE,
    OPEN_PR,
    OPEN_CI_RUN,
    OPEN_ISSUE,
    REFRESH_ISSUE,
    REFRESH_PR,
    ASSIGN_ME,
    UNASSIGN_ME,
    ADD_FAVOURITE,
    REMOVE_FAVOURITE,
    MARK_COMMENTS_HANDLED,
    DELETE_SESSION_FOLDER,
    SHOW_SESSION,
    OPEN_SESSION,
    REOPEN_SESSION,
    OPEN_CONSOLE,
    VERIFY_REPO,
    OPEN_REPO_SESSION,
    DISMISS_MERGED,
    HISTORY,
    DEPENDENCY_CHART,
]
