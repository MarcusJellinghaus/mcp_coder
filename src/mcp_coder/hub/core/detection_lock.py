"""The lock around the hub's calls into G2 session assessment and detection.

G2's process / window detection keeps module-global caches, so the ``sessions``
source and the launch cycle never run it at the same time; both import this
one lock.
"""

from __future__ import annotations

import threading

DETECTION_LOCK = threading.Lock()
