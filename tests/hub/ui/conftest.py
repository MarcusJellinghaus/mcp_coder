"""Qt platform for the hub UI tests: offscreen unless the caller set one.

Set at import, before pytest-qt creates the QApplication, so unattended runs
(CI, executors, desktops) never open a window. No PySide6 import here: the
tests skip at module level where Qt is not installed.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
